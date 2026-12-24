# src/qadalys/storage/exporter.py
import csv
from dataclasses import asdict
from pathlib import Path
from domain.entities import Vehicle, ViolationRecord


def export_run_csv(out_dir: Path, vehicles: dict[str, Vehicle], violations: list[ViolationRecord]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)

    veh_rows = [
        {
            "veh_id": v.veh_id,
            "veh_class": v.veh_class.value,
            "origin_type": v.origin_type,
            "entry_node": v.entry_node,
            "spawn_time_s": v.spawn_time_s,
            "exit_time_s": v.exit_time_s,
            "phase": v.phase.value,
            "exempt": v.is_exempt,
            "had_violation": v.had_violation,
        }
        for v in vehicles.values()
    ]
    with (out_dir / "vehicles.csv").open("w", newline="", encoding="utf-8") as f:
        if veh_rows:
            writer = csv.DictWriter(f, fieldnames=list(veh_rows[0].keys()))
            writer.writeheader()
            writer.writerows(veh_rows)

    viol_rows = [asdict(rec) for rec in violations]
    with (out_dir / "violations.csv").open("w", newline="", encoding="utf-8") as f:
        if viol_rows:
            writer = csv.DictWriter(f, fieldnames=list(viol_rows[0].keys()))
            writer.writeheader()
            writer.writerows(viol_rows)
