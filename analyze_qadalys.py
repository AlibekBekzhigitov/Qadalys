import argparse
from pathlib import Path
import pandas as pd


BINS = [0, 900, 1800, 2700, 3600, 4500, 5400, 6300, 7201]
LABELS = ["17:30-17:45", "17:45-18:00", "18:00-18:15", "18:15-18:30",
          "18:30-18:45", "18:45-19:00", "19:00-19:15", "19:15-19:30"]

def load_violations(data_dir: Path) -> pd.DataFrame:
    files = sorted(data_dir.rglob("violations*.csv"))
    if not files:
        raise FileNotFoundError(f"No violations*.csv found in {data_dir}")
    dfs = [pd.read_csv(f) for f in files]
    return pd.concat(dfs, ignore_index=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    base_dir = Path(__file__).resolve().parent
    parser.add_argument("--data-dir", type=Path, default=base_dir / "data" / "outputs")
    parser.add_argument("--out-dir", type=Path, default=base_dir / "paper_tables")

    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    df = load_violations(args.data_dir)
    df["time_bin"] = pd.cut(df["timestamp_s"], bins=BINS, labels=LABELS, right=False)

    # Table 1: Violation code x vehicle class per seed
    t1 = df.groupby(["seed", "code", "veh_class"]).size().reset_index(name="count")
    t1["pct_of_seed"] = (
        t1["count"] / t1.groupby("seed")["count"].transform("sum") * 100
    ).round(2)
    t1["pct_within_code"] = (
        t1["count"] / t1.groupby(["seed", "code"])["count"].transform("sum") * 100
    ).round(2)
    t1.to_csv(args.out_dir / "paper_table1_code_by_vehicle.csv", index=False)

    # Table 2: 15-minute timeline aggregated across seeds
    tl_seed = df.groupby(["seed", "time_bin"], observed=False).size().reset_index(name="events")
    t2 = (
        tl_seed.groupby("time_bin", observed=False)["events"]
        .agg(mean="mean", std="std", min="min", max="max", total="sum")
        .reset_index()
    )
    t2[["mean", "std"]] = t2[["mean", "std"]].round(2)
    t2["pct_of_total"] = (t2["total"] / t2["total"].sum() * 100).round(2)
    t2.to_csv(args.out_dir / "paper_table2_timeline_15min.csv", index=False)

    # Table 3: Per-node metrics (mean +/- std) if by_node_metrics.csv exists
    by_node_files = sorted(args.data_dir.rglob("by_node_metrics.csv"))
    if by_node_files:
        bn = pd.concat([pd.read_csv(f) for f in by_node_files], ignore_index=True)
        t3 = (
            bn.groupby("node_id")
            .agg(
                length_m=("length_m", "first"),
                total_mean=("total", "mean"),
                total_std=("total", "std"),
                det_pct_mean=("det_pct", "mean"),
                det_pct_std=("det_pct", "std"),
                occluded_mean=("occluded", "mean"),
                occ_pct_mean=("occ_pct", "mean"),
                occ_pct_std=("occ_pct", "std"),
            )
            .reset_index()
            .round(2)
        )
        t3.to_csv(args.out_dir / "paper_table3_by_node_agg.csv", index=False)

    print(f"Saved paper tables to {args.out_dir.resolve()} ({df['seed'].nunique()} seeds, {len(df)} events).")


if __name__ == "__main__":
    main()