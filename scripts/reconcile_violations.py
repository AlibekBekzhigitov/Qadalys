import csv
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_ROOT = ROOT / "data/outputs"


def _parse_bool(val: str | None) -> bool:
    return (val or "").strip().lower() in {"1", "true", "yes"}


def reconcile_run(run_dir: Path) -> None:
    with (run_dir / "vehicles.csv").open("r", encoding="utf-8") as f:
        vehicles = list(csv.DictReader(f))
    with (run_dir / "violations.csv").open("r", encoding="utf-8") as f:
        violations = list(csv.DictReader(f))

    veh_by_id = {r["veh_id"]: r for r in vehicles}
    flagged_ids = {r["veh_id"] for r in vehicles if _parse_bool(r.get("had_violation"))}
    logged_ids = {r["veh_id"] for r in violations}

    flagged_not_logged = flagged_ids - logged_ids
    logged_not_flagged = logged_ids - flagged_ids
    missing_in_vehicles = logged_ids - set(veh_by_id)

    print(
        f"[{run_dir.name}] total={len(vehicles)} | flagged_veh={len(flagged_ids)} | "
        f"logged_veh={len(logged_ids)} | flagged_not_logged={len(flagged_not_logged)} | "
        f"logged_not_flagged={len(logged_not_flagged)} | missing_veh={len(missing_in_vehicles)}"
    )
    if flagged_not_logged:
        by_cls = Counter(veh_by_id[vid].get("veh_class", "?") for vid in flagged_not_logged if vid in veh_by_id)
        print("  flagged_not_logged by class:", dict(by_cls))
    if logged_not_flagged:
        by_code = Counter(r.get("code", "?") for r in violations if r["veh_id"] in logged_not_flagged)
        print("  logged_not_flagged by code:", dict(by_code))


def main() -> None:
    dirs = sorted(
        p for p in OUT_ROOT.iterdir()
        if p.is_dir() and (p / "vehicles.csv").exists() and (p / "violations.csv").exists()
    )
    for d in dirs:
        reconcile_run(d)


if __name__ == "__main__":
    main()
