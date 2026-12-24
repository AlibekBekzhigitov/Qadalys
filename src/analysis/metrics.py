import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def _parse_bool(val: str | None) -> bool:
    return (val or "").strip().lower() in {"1", "true", "yes"}


def find_outputs_dir(root: Path) -> Path | None:
    candidates = [
        root / "data/outputs",
        root / "outputs",
    ]
    for p in candidates:
        if p.exists() and any(d.is_dir() and (d / "vehicles.csv").exists() for d in p.iterdir()):
            return p
    return candidates[0] if candidates[0].exists() else None


def load_segment_lengths(root: Path) -> dict[str, float]:
    cfg_candidates = [
        root / "config/scenarios/clear_1730_1930.json",
        root / "config/Scenarios/lear_1730_1930.json",
        root / "config/Scenarios/clear_1730_1930.json",
    ]
    for p in cfg_candidates:
        if p.exists():
            cfg = json.loads(p.read_text(encoding="utf-8"))
            return {s["node_id"]: float(s["length_m"]) for s in cfg.get("segments", [])}
    return {}


def analyze_run(run_dir: Path) -> dict:
    with (run_dir / "vehicles.csv").open("r", encoding="utf-8") as f:
        vehicles = list(csv.DictReader(f))
    with (run_dir / "violations.csv").open("r", encoding="utf-8") as f:
        violations = list(csv.DictReader(f))

    flagged_ids = {v["veh_id"] for v in vehicles if _parse_bool(v.get("had_violation"))}
    logged_ids = {r["veh_id"] for r in violations}
    cam_detected_veh = {r["veh_id"] for r in violations if _parse_bool(r.get("detected_by_camera"))}

    flagged_not_logged = len(flagged_ids - logged_ids)
    logged_not_flagged = len(logged_ids - flagged_ids)

    total_events = len(violations)
    total_det = sum(1 for r in violations if _parse_bool(r.get("detected_by_camera")))
    total_occ = sum(1 for r in violations if _parse_bool(r.get("occluded_by_bus")))

    return {
        "run": run_dir.name,
        "vehicles": len(vehicles),
        "flagged_viol_veh": len(flagged_ids),
        "logged_viol_veh": len(logged_ids),
        "flagged_not_logged_veh": flagged_not_logged,
        "logged_not_flagged_veh": logged_not_flagged,
        "cam_detected_vehicles": len(cam_detected_veh),
        "vehicle_recall_pct": round(len(cam_detected_veh) / len(logged_ids) * 100, 2) if logged_ids else 0.0,
        "flagged_detected_pct": round(len(cam_detected_veh) / len(flagged_ids) * 100, 2) if flagged_ids else 0.0,
        "events_total": total_events,
        "event_detect_pct": round(total_det / total_events * 100, 2) if total_events else 0.0,
        "event_occluded_pct": round(total_occ / total_events * 100, 2) if total_events else 0.0,
    }


def print_and_collect_nodes(run_dir: Path, seg_lengths: dict[str, float]) -> list[dict]:
    with (run_dir / "violations.csv").open("r", encoding="utf-8") as f:
        violations = list(csv.DictReader(f))

    by_node = defaultdict(lambda: {"total": 0, "det": 0, "occ": 0, "veh": set(), "codes": Counter()})
    for r in violations:
        node = r["node_id"]
        st = by_node[node]
        st["total"] += 1
        st["det"] += int(_parse_bool(r.get("detected_by_camera")))
        st["occ"] += int(_parse_bool(r.get("occluded_by_bus")))
        st["veh"].add(r["veh_id"])
        st["codes"][r["code"]] += 1

    print(f"\n=== {run_dir.name} (by node) ===")
    rows = []
    for node in sorted(by_node):
        st = by_node[node]
        total = st["total"]
        uniq_veh = len(st["veh"])
        det_pct = (st["det"] / total * 100) if total else 0.0
        occ_pct = (st["occ"] / total * 100) if total else 0.0
        ratio = (total / uniq_veh) if uniq_veh else 0.0
        len_m = seg_lengths.get(node)
        len_tag = f"{int(len_m)}m" if len_m is not None else "?m"
        top_codes = ", ".join(f"{k}:{v}" for k, v in st["codes"].most_common())
        print(
            f"  {node} ({len_tag:>4}): veh={uniq_veh:3d} total={total:4d} ratio={ratio:.2f} | "
            f"det={det_pct:5.1f}% | occ={st['occ']:2d} ({occ_pct:4.2f}%) | {top_codes}"
        )
        rows.append(
            {
                "run": run_dir.name,
                "node_id": node,
                "length_m": int(len_m) if len_m is not None else "",
                "unique_veh": uniq_veh,
                "total": total,
                "events_per_veh": round(ratio, 2),
                "detected": st["det"],
                "det_pct": round(det_pct, 2),
                "occluded": st["occ"],
                "occ_pct": round(occ_pct, 2),
            }
        )
    return rows


def main() -> None:
    out_root = find_outputs_dir(ROOT)
    if out_root is None or not out_root.exists():
        print(f"No outputs directory found under {ROOT}")
        return

    run_dirs = sorted(
        p for p in out_root.iterdir()
        if p.is_dir() and (p / "vehicles.csv").exists() and (p / "violations.csv").exists()
    )
    if not run_dirs:
        print(f"No run folders with CSVs in {out_root}")
        return

    seg_lengths = load_segment_lengths(ROOT)
    summary_rows = []
    node_rows = []

    for d in run_dirs:
        r = analyze_run(d)
        summary_rows.append(r)
        print(
            f"{r['run']}: flagged={r['flagged_viol_veh']} logged={r['logged_viol_veh']} "
            f"(fnl={r['flagged_not_logged_veh']}, lnf={r['logged_not_flagged_veh']}) | "
            f"recall_veh={r['vehicle_recall_pct']}% | "
            f"events={r['events_total']} det={r['event_detect_pct']}% occ={r['event_occluded_pct']}%"
        )
        node_rows.extend(print_and_collect_nodes(d, seg_lengths))

    summary_path = out_root / "summary_metrics.csv"
    with summary_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(summary_rows[0].keys()))
        writer.writeheader()
        writer.writerows(summary_rows)

    if node_rows:
        node_path = out_root / "by_node_metrics.csv"
        with node_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(node_rows[0].keys()))
            writer.writeheader()
            writer.writerows(node_rows)

    print(f"\nsaved {summary_path}")


if __name__ == "__main__":
    main()
