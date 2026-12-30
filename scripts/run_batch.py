# scripts/run_batch.py
"""python scripts/run_batch.py                 seeds 42-44 -> data/outputs/clear_peak_seed_N/
python scripts/run_batch.py --experiments   6 scenarios x 30 seeds (about 25 min)
                                            -> data/outputs/v11_summary_*.csv
"""
import csv
import json
import statistics as st
import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from engine.step import Config, CorridorEngine, Engine  # noqa: E402
from storage.exporter import export_run_csv             # noqa: E402

OUT = ROOT / "data" / "outputs"
CFG_PATH = ROOT / "config" / "Scenarios" / "clear_1730_1930.json"
CAMS = ("video_6m", "video_10m", "shot_6m", "shot_10m")
CODES = ("BUS_LANE_RIDE", "RED_LIGHT_BUS_LANE_ESCAPE", "FAKE_RIGHT_TURN")


def scenarios(base):
    neck = lambda k: tuple(35 if i == k - 1 else g for i, g in enumerate(base.greens))
    return {
        "equal_signals": base,
        "uniform_geometry": replace(base, lengths=(500,) * 7, yards_per_min=(.6,) * 7),
        "bottleneck_N3": replace(base, greens=neck(3)),
        "bottleneck_N6": replace(base, greens=neck(6)),
        "N6_demand_055": replace(base, greens=neck(6), demand_veh_s=0.55),
        "N6_demand_045": replace(base, greens=neck(6), demand_veh_s=0.45),
    }


def share(rs, cam, kind):
    """Pooled %. Occlusion and read error: of events the camera saw; not_in_view: of all."""
    tot = sum(int(r["events"]) for r in rs)
    nv = sum(int(r[f"{cam}:not_in_view"]) for r in rs)
    den = tot if kind in ("not_in_view", "detected") else tot - nv
    return round(100 * sum(int(r[f"{cam}:{kind}"]) for r in rs) / den, 2) if den else 0.0


def summarise(rs):
    seeds = sorted({r["seed"] for r in rs})
    per = lambda key: [sum(float(r[key]) for r in rs if r["seed"] == s) for s in seeds]
    out = {"seeds": len(seeds)}
    for key in ("events", "BUS_LANE_RIDE", "RED_LIGHT_BUS_LANE_ESCAPE", "FAKE_RIGHT_TURN", "box_blockers"):
        out[key] = round(st.mean(per(key)), 1)
    out["events_sd"] = round(st.stdev(per("events")), 1)
    out["speed_mps"] = round(st.mean(float(r["general_speed_mps"]) for r in rs), 2)
    for cam in CAMS:
        for kind in ("detected", "occluded", "occluded_by_bus", "not_in_view"):
            out[f"{cam}:{kind}_pct"] = share(rs, cam, kind)
    return out


def write(path, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    print("saved", path)


def experiments(base):
    overall, nodes = [], []
    for name, cfg in scenarios(base).items():
        rows = []
        for seed in range(30):
            e = Engine(cfg, seed).run()
            for k in range(7):
                evs = [x for x in e.events if x["node"] == k]
                row = {"seed": seed, "node": k + 1, "events": len(evs),
                       "box_blockers": sum(b["node"] == k for b in e.box_events),
                       "general_speed_mps": round(e.speed_sum[k] / max(e.speed_n[k], 1), 2)}
                for code in CODES:
                    row[code] = sum(x["code"] == code for x in evs)
                for n, cam in enumerate(CAMS):
                    for o in ("detected", "occluded", "not_in_view"):
                        row[f"{cam}:{o}"] = sum(x["outcome"][n] == o for x in evs)
                    row[f"{cam}:occluded_by_bus"] = sum(
                        x["outcome"][n] == "occluded" and x["bus_block"][n] for x in evs)
                rows.append(row)
        overall.append({"scenario": name, **summarise(rows)})
        nodes += [{"scenario": name, "node": k, **summarise([r for r in rows if r["node"] == k])}
                  for k in range(1, 8)]
        print("done", name, flush=True)
    write(OUT / "v11_summary_overall.csv", overall)
    write(OUT / "v11_summary_by_node.csv", nodes)


def main() -> None:
    cfg = json.loads(CFG_PATH.read_text(encoding="utf-8"))
    base = Config.from_json(cfg)
    if "--experiments" in sys.argv:
        experiments(base)
        return
    for seed in (42, 43, 44):
        engine = CorridorEngine(run_id=cfg["run_id"], seed=seed, config=base).run()
        export_run_csv(OUT / f"{cfg['run_id']}_seed_{seed}", engine.vehicles, engine.violations)
        print(f"seed={seed}: vehicles={len(engine.vehicles)}, violations={len(engine.violations)}")


if __name__ == "__main__":
    main()
