#!/usr/bin/env python3
"""End-to-end smoke test against the wheel-installed command entry points."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def run(command: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    print("+", " ".join(command), flush=True)
    completed = subprocess.run(command, cwd=cwd, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if completed.returncode:
        print(completed.stdout, flush=True)
        completed.check_returncode()
    return completed


def limit_tree_values(path: Path, names: tuple[str, ...]) -> dict[str, float]:
    """First entry of the given branches of Combine's limit tree, read in a fresh interpreter."""
    if not path.is_file():
        raise RuntimeError(f"Combine did not write {path}")
    code = ("import json, sys, ROOT; f = ROOT.TFile.Open(sys.argv[1]); t = f.Get('limit'); "
            "assert t and t.GetEntry(0) > 0, 'no limit tree entry'; "
            "print(json.dumps({n: float(getattr(t, n)) for n in sys.argv[2:]}))")
    out = run([sys.executable, "-c", code, str(path), *names]).stdout
    return json.loads(out.strip().splitlines()[-1])


def main() -> int:
    card = Path(__file__).resolve().parent / "data" / "counting.txt"
    for command in ("combine", "text2workspace.py", "higgs-combine-tool-doctor"):
        if shutil.which(command) is None:
            raise RuntimeError(f"Missing installed command: {command}")

    doctor = run(["higgs-combine-tool-doctor", "--json"])
    report = json.loads(doctor.stdout)
    if not report["ok"] or report["higgs_combine_tool_version"] != "11.1.0.post1":
        raise RuntimeError(f"Unexpected doctor report: {report}")

    with tempfile.TemporaryDirectory(prefix="higgs-combine-tool-smoke-") as tmp:
        workdir = Path(tmp)
        workspace = workdir / "workspace.root"
        t2w = run(["text2workspace.py", str(card), "-o", str(workspace)], cwd=workdir)
        print(t2w.stdout)
        if not workspace.is_file() or workspace.stat().st_size == 0:
            raise RuntimeError("text2workspace.py did not create a workspace")

        fit = run(
            [
                "combine",
                "-M",
                "AsymptoticLimits",
                str(workspace),
                "-t",
                "-1",
                "--expectSignal",
                "1",
                "--run",
                "blind",
            ],
            cwd=workdir,
        )
        print(fit.stdout)
        if "<<< v11.1.0 >>>" not in fit.stdout or "Expected 50.0%" not in fit.stdout:
            raise RuntimeError("Combine did not complete the expected blind limit")

        # Upstream regression test of PR #1345: on variable-width bins the pre-fit Asimov at
        # shape = 0, +1 and -1 must reproduce the RooHistPdf templates.
        data = card.parent
        shutil.copy(data / "datacard_RooHistPdf_variable_binning.txt", workdir)
        test = str(data / "histpdf_variable_binning.py")
        run([sys.executable, test, "make"], cwd=workdir)
        run(["text2workspace.py", "datacard_RooHistPdf_variable_binning.txt", "-o", "ws_variable_binning.root",
             "--X-allow-no-background"], cwd=workdir)
        check = run([sys.executable, test, "check", "ws_variable_binning.root"], cwd=workdir)
        print(check.stdout)

        # Local fix (not yet upstream): ModelBuilder compared RooWorkspace::arg() with None to
        # defer a formula rateParam until its dependents exist. ROOT 6.40 raises TypeError there.
        run(["text2workspace.py", str(data / "rateparam_formula_order.txt"), "-o", "ws_rateparam.root"],
            cwd=workdir)
        run(["combine", "-M", "MultiDimFit", "ws_rateparam.root", "--algo", "none", "-n", ".rateparam",
             "--setParameters", "base=3", "--freezeParameters", "base", "--saveSpecifiedFunc", "half,twice"],
            cwd=workdir)
        values = limit_tree_values(workdir / "higgsCombine.rateparam.MultiDimFit.mH120.root", ("half", "twice"))
        if abs(values["half"] - 1.5) > 1e-6 or abs(values["twice"] - 3.0) > 1e-6:
            raise RuntimeError(f"Unexpected formula rateParams at base = 3: {values}")
        print("formula rateParams at base = 3:", values)

        # Backport of PR #1348: collecting impacts reads each parameter's constraint with
        # prefit_from_workspace, which compared null C++ pointers with None. ROOT 6.40 raises
        # TypeError there for any parameter without a constraint pdf, such as this card's
        # free background normalisation bkgnorm.
        run(["text2workspace.py", str(data / "counting_control.txt"), "-o", "ws_control.root"], cwd=workdir)
        impacts = ["combineTool.py", "-M", "Impacts", "-d", "ws_control.root", "-m", "125", "-t", "-1",
                   "--expectSignal", "1"]
        run(impacts + ["--doInitialFit", "--robustFit", "1"], cwd=workdir)
        run(impacts + ["--doFits", "--robustFit", "1"], cwd=workdir)
        run(impacts + ["-o", "impacts.json"], cwd=workdir)
        result = json.loads((workdir / "impacts.json").read_text())
        params = {row["name"]: row for row in result["params"]}
        types = {name: row["type"] for name, row in params.items()}
        if (types != {"lumi": "Gaussian", "bkg": "Gaussian", "bkgnorm": "Unconstrained"}
                or [poi["name"] for poi in result["POIs"]] != ["r"]):
            raise RuntimeError(f"Unexpected impacts: {result}")
        for name in ("lumi", "bkg"):
            low, mid, high = params[name]["prefit"]
            if not (abs(mid) < 1e-6 and abs(high - mid - 1) < 1e-3 and abs(mid - low - 1) < 1e-3):
                raise RuntimeError(f"Unexpected prefit constraint for {name}: {params[name]['prefit']}")
        if params["bkgnorm"]["prefit"] != [1.0, 1.0, 1.0]:
            raise RuntimeError(f"Unexpected prefit for bkgnorm: {params['bkgnorm']['prefit']}")
        if not all(params[name]["impact_r"] > 0 for name in params):
            raise RuntimeError(f"Missing impacts on r: {params}")
        print("impacts:", {name: round(row["impact_r"], 4) for name, row in params.items()})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
