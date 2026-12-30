# scripts/paper_stats.py
"""Recompute every number in the v1.1 paper -> data/outputs/paper_stats.json (about 40 min).

python scripts/paper_stats.py                 all scenarios and the trigger sweep
python scripts/paper_stats.py equal_signals   one scenario, no sweep
"""
import json
import statistics as st
import sys
from dataclasses import replace

import run_batch as R

SEEDS = range(30)
CAMS = R.CAMS
T95 = 2.045                                     # Student t, 29 degrees of freedom


def ci(x):
    return round(st.mean(x), 1), round(T95 * st.stdev(x) / len(x) ** .5, 1)


def pct(a, b):
    return 100 * a / b if b else 0.0


def occ_of_seen(events, n):
    return pct(sum(x["outcome"][n] == "occluded" for x in events),
               sum(x["outcome"][n] != "not_in_view" for x in events))


def scenario_stats(cfg):
    runs, box = [], []
    for s in SEEDS:
        e = R.Engine(cfg, s).run()
        runs.append(e.events)
        box.append(e.box_events)
    ev = [x for r in runs for x in r]
    d = {"events": (round(st.mean(map(len, runs)), 1), round(st.stdev(map(len, runs)), 1)),
         "types": {t: round(pct(sum(x["code"] == t for x in ev), len(ev)), 2) for t in R.CODES},
         "classes": {c: round(pct(sum(x["cls"] == c for x in ev), len(ev)), 1)
                     for c in ("car", "moto", "truck")},
         "box": round(sum(map(len, box)) / len(SEEDS), 1)}
    for n, cam in enumerate(CAMS):
        out = [x["outcome"][n] for x in ev]
        occluded = out.count("occluded")
        d[cam] = {o: round(pct(out.count(o), len(out)), 1)
                  for o in ("detected", "occluded", "read_error", "not_in_view")}
        d[cam]["per_seed"] = [occ_of_seen(r, n) for r in runs]
        d[cam]["occ_of_seen"] = ci(d[cam]["per_seed"])
        d[cam]["bus_share"] = round(pct(sum(x["outcome"][n] == "occluded" and x["bus_block"][n]
                                            for x in ev), occluded), 1)
    d["node_events"] = [round(sum(x["node"] == k for x in ev) / len(SEEDS), 1) for k in range(7)]
    d["node_box"] = [round(sum(b["node"] == k for r in box for b in r) / len(SEEDS), 1) for k in range(7)]
    d["node_shot"] = [round(occ_of_seen([x for x in ev if x["node"] == k], 2), 1) for k in range(7)]
    d["bins"] = []
    for b in range(8):                          # equal 15-minute bins
        c = [sum(int(x["t"] // 900) == b for x in r) for r in runs]
        d["bins"].append((round(st.mean(c), 1), round(st.stdev(c), 1)))
    return d


def trigger_sweep(cfg):
    out = {}
    for trig in (10, 20, 30, 40):
        runs = [R.Engine(replace(cfg, trigger_m=float(trig)), s).run().events for s in SEEDS]
        for n, cam in ((2, "shot_6m"), (3, "shot_10m")):
            total = sum(map(len, runs))
            seen = sum(x["outcome"][n] != "not_in_view" for r in runs for x in r)
            out[f"{trig}_{cam}"] = {"occ": ci([occ_of_seen(r, n) for r in runs]),
                                    "seen_share": round(pct(seen, total), 1)}
    return out


def main():
    base = R.Config.from_json(json.loads(R.CFG_PATH.read_text(encoding="utf-8")))
    scen = R.scenarios(base)
    names = sys.argv[1:] or list(scen)
    S = {n: scenario_stats(scen[n]) for n in names}
    if "equal_signals" in S:
        for n in names[1:]:
            a, b = S[n]["shot_6m"]["per_seed"], S["equal_signals"]["shot_6m"]["per_seed"]
            S[n]["diff_vs_equal"] = ci([x - y for x, y in zip(a, b)])
    for n in names:
        for cam in CAMS:
            S[n][cam].pop("per_seed")
    if not sys.argv[1:]:
        S["sens"] = trigger_sweep(scen["equal_signals"])
    (R.OUT / "paper_stats.json").write_text(json.dumps(S, indent=1), encoding="utf-8")
    print("saved", R.OUT / "paper_stats.json")


if __name__ == "__main__":
    main()