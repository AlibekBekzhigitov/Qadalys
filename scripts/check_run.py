import csv
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def check_dir(run_dir: Path) -> None:
    veh_path = run_dir / "vehicles.csv"
    viol_path = run_dir / "violations.csv"

    with veh_path.open("r", encoding="utf-8") as f:
        vehicles = {row["veh_id"]: row for row in csv.DictReader(f)}

    with viol_path.open("r", encoding="utf-8") as f:
        violations = list(csv.DictReader(f))

    exempt_hits = [r for r in violations if r["veh_class"] in {"bus", "emergency"}]
    missing_ids = [r["veh_id"] for r in violations if r["veh_id"] not in vehicles]
    occluded = sum(1 for r in violations if r["occluded_by_bus"] == "True")
    detected = sum(1 for r in violations if r["detected_by_camera"] == "True")

    total_v = len(viol_rows := violations)
    occ_share = (occluded / total_v * 100) if total_v else 0.0
    det_share = (detected / total_v * 100) if total_v else 0.0

    print(f"[{run_dir.name}] vehicles={len(vehicles)} violations={total_v}")
    print(f"  exempt_in_violations={len(exempt_hits)} missing_veh_id={len(missing_ids)}")
    print(f"  detected={det_share:.1f}% occluded_by_bus={occ_share:.1f}%")
    print("  by_code:", dict(Counter(r["code"] for r in viol_rows)))


def main() -> None:
    out_root = ROOT / "data/outputs"
    dirs = sorted(p for p in out_root.iterdir() if p.is_dir())
    for d in dirs:
        check_dir(d)


if __name__ == "__main__":
    main()
