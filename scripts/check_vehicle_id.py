import csv
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_ROOT = ROOT / "data/outputs"


def check_run(run_dir: Path) -> None:
    with (run_dir / "vehicles.csv").open("r", encoding="utf-8") as f:
        veh_rows = list(csv.DictReader(f))
    with (run_dir / "violations.csv").open("r", encoding="utf-8") as f:
        viol_rows = list(csv.DictReader(f))

    veh_ids = [r["veh_id"] for r in veh_rows]
    veh_counts = Counter(veh_ids)
    dup_veh = {k: v for k, v in veh_counts.items() if v > 1}

    viol_by_veh = Counter(r["veh_id"] for r in viol_rows)
    multi_viol = sum(1 for v in viol_by_veh.values() if v > 1)

    node_veh = defaultdict(set)
    node_events = Counter()
    for r in viol_rows:
        node_veh[r["node_id"]].add(r["veh_id"])
        node_events[r["node_id"]] += 1

    print(f"[{run_dir.name}] rows={len(veh_rows)} unique_veh_id={len(veh_counts)} dup_veh_id={len(dup_veh)}")
    print(
        f"  viol_unique_veh={len(viol_by_veh)} viol_events={len(viol_rows)} "
        f"veh_with_2plus_events={multi_viol}"
    )
    for node in sorted(node_events):
        u = len(node_veh[node])
        e = node_events[node]
        ratio = e / u if u else 0.0
        print(f"  {node}: unique_veh={u:4d} events={e:4d} ratio={ratio:.2f}")


def main() -> None:
    dirs = sorted(
        p for p in OUT_ROOT.iterdir()
        if p.is_dir() and (p / "vehicles.csv").exists() and (p / "violations.csv").exists()
    )
    for d in dirs:
        check_run(d)


if __name__ == "__main__":
    main()
