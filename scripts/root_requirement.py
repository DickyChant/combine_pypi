"""Read the exact ROOT requirement shared by build, runtime and wheel checks."""
from pathlib import Path
import re


def root_requirement(project=None):
    project = Path(project) if project else Path(__file__).resolve().parents[1] / 'pyproject.toml'
    # Works in the supported Python 3.10 runtime without an extra TOML dependency.
    pins = set(re.findall(r'"(root==[0-9A-Za-z.]+)"', project.read_text()))
    if len(pins) != 1:
        raise RuntimeError(f'Build and runtime ROOT pins must agree; found {sorted(pins)}')
    return pins.pop()


if __name__ == '__main__':
    print(root_requirement())
