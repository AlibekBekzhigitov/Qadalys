import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from viz.qadalys_reply import run_qadalys_replay

SEG_LENGTHS = {
    "N1": 300.0,
    "N2": 350.0,
    "N3": 250.0,
    "N4": 400.0,
    "N5": 450.0,
    "N6": 550.0,
    "N7": 400.0,
}


def main() -> None:
    run_name = sys.argv[1] if len(sys.argv) > 1 else "clear_peak_seed_42"
    run_dir = ROOT / "data/outputs" / run_name
    if not run_dir.exists():
        raise FileNotFoundError(f"Run dir not found: {run_dir}")
    run_qadalys_replay(run_dir, SEG_LENGTHS)


if __name__ == "__main__":
    main()
