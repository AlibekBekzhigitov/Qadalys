import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from viz.pygame_viewer import run_viewer


def main() -> None:
    out_root = ROOT / "data/outputs"
    run_dirs = sorted(
        p for p in out_root.iterdir()
        if p.is_dir() and (p / "violations.csv").exists()
    )
    if not run_dirs:
        print(f"No runs found in {out_root}")
        return
    run_viewer(run_dirs)


if __name__ == "__main__":
    main()
