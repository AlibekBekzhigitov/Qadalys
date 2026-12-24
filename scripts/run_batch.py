# scripts/run_batch.py
import json
from pathlib import Path
from engine.step import CorridorEngine
from storage.exporter import export_run_csv




def main() -> None:
    root = Path(__file__).resolve().parents[1]
    cfg = json.loads((root / "config/scenarios/clear_1730_1930.json").read_text(encoding="utf-8"))
    seeds = [42, 43, 44]
    total_steps = int(cfg["timeline"]["end_s"] / cfg["dt_s"])

    for seed in seeds:
        engine = CorridorEngine(run_id=cfg["run_id"], seed=seed, config=cfg)
        for _ in range(total_steps):
            engine.step()
        out_dir = root / "data/outputs" / f"{cfg['run_id']}_seed_{seed}"
        export_run_csv(out_dir, engine.vehicles, engine.violations)
        print(f"seed={seed}: vehicles={len(engine.vehicles)}, violations={len(engine.violations)}")


if __name__ == "__main__":
    main()
