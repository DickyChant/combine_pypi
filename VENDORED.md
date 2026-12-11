# Vendored Combine source

`vendor/CombinedLimit` is derived from
`cms-analysis/HiggsAnalysis-CombinedLimit` tag `v11.1.0`, commit
`32ec10560659dbbd12da045840f1bc7acd7c70a9`.

Included paths:

- `CMakeLists.txt`, `LICENSE`
- `bin/`, `interface/`, `src/`, `python/`, `scripts/`
- runtime `data/` except the large `data/ci/` and `data/tutorials/` trees and
  binary `.root` benchmark fixtures

Local modification:

- `CMakeLists.txt` wraps `add_subdirectory(test)` in the existing
  `BUILD_TESTS` option. The changed lines carry an inline modification notice.
- Its Python/script source inputs use `CMAKE_CURRENT_SOURCE_DIR` so the source
  can be included by the wheel wrapper with `add_subdirectory()`.
- Native artifacts use the existing configurable `CMAKE_INSTALL_*DIR`
  variables instead of hard-coded `bin`, `lib`, and `include` destinations, so
  they remain private to the `cms_combine` wheel package.
- Boost discovery permits CMake's standard `FindBoost` module instead of
  requiring `BoostConfig.cmake`, which AlmaLinux 8's `boost-devel` package does
  not provide; the component targets are linked directly so their include paths
  and transitive dependencies remain attached.
- `python/ModelTools.py` (since `11.0.0.post2`, not yet upstream): `ModelBuilder.doRateParams`
  tested whether a formula `rateParam`'s dependents exist with `self.out.arg(a) != None`. PyROOT in
  ROOT 6.40 raises `TypeError` for a null pointer compared with `None`, so `text2workspace.py`
  failed on any card whose formula `rateParam` names a parameter created later, instead of
  deferring it. The two comparisons are truth tests now, as in #1348.
  `tests/data/rateparam_formula_order.txt` and `tests/smoke_test.py` cover it.

Historical backport (original wheel version `11.0.0.post1`):

- [cms-analysis/HiggsAnalysis-CombinedLimit#1345](https://github.com/cms-analysis/HiggsAnalysis-CombinedLimit/pull/1345),
  merged into `main` as commits `ea37fee`, `38a1e40` and `f46337c`, cherry-picked onto `v11.0.0`.
  It changes `src/FitDiagnostics.cc`, `src/ToyMCSamplerOpt.cc` and `src/VerticalInterpHistPdf.cc`
  so that `createHistogram` is asked for densities (`RooFit::Scaling(false)`). The only
  conflict was an `#include` line in `VerticalInterpHistPdf.cc`; both includes are kept.
  The upstream regression test and its datacard are copied to `tests/data/`.

Historical backport (original wheel version `11.0.0.post2`):

- [cms-analysis/HiggsAnalysis-CombinedLimit#1348](https://github.com/cms-analysis/HiggsAnalysis-CombinedLimit/pull/1348),
  merged into `main` as commit `b63b0c50`, applied unchanged to `python/tool_base/utils.py` (its
  other file, `test/diffNuisances.py`, is not vendored). `prefit_from_workspace` compared null C++
  pointers with `None`, which PyROOT in ROOT 6.40 rejects with a `TypeError`, so
  `combineTool.py -M Impacts` failed for any parameter without a constraint pdf (a `rateParam`,
  a `flatParam`, an extra floating parameter). `tests/data/counting_control.txt` and the Impacts
  step of `tests/smoke_test.py` cover it.

The ROOT-wheel relocation is not a vendored-source change. It is applied only
to the ephemeral build environment by `scripts/prepare_root.py` after an exact
distribution-version check.

Upgrade to `v11.1.0` (wheel `11.1.0.post1`): `scripts/update_combine.py v11.1.0` merged the release with
the packaging changes and the three backports above without conflicts; none of them is in v11.1.0.
The vendored tree equals an independent v11.1.0 + #1345 vendoring of the same paths except for the
#1348 and `ModelTools.py` fixes. Upstream `CMakeLists.txt` is identical in v11.0.0 and v11.1.0.
