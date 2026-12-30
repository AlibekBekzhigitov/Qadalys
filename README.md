# Qadalys — Bus-Lane Violation and Camera Occlusion Simulation

Agent-based microsimulation of one direction of a seven-node signalised corridor (`N1`–`N7`) in the evening peak. It models intrusions into the dedicated bus lane (`A`), box blocking, and what a roadside enforcement camera can and cannot read. The engine is pure Python; `pygame` is only needed for the visualisers.

**v1.1 is a rebuilt model.** Version 1 (tag `v1`) had errors that invalidate its main spatial finding, and its numbers should not be cited. Read the [current paper](https://doi.org/10.13140/RG.2.2.10013.96484), or see [What was wrong in v1](#what-was-wrong-in-v1).

## Demo

![Qadalys illustrative animation](demo.gif)

**This GIF is an illustration, not a replay of the model.** `src/viz/sketch_replay.py` generates its own vehicle movement, pedestrians and turns, shows two directions of travel, and has the label `Jam: N5–N6` hard-coded. Only the counters are read from `violations.csv`, and those shown in this GIF come from v1.

## Key result

How the camera captures a plate matters more for occlusion than where on the corridor it stands. Values are the occluded share (%) of violations the camera saw, pooled over 30 seeds.

| Scenario | Events per run | Video, 6 m | Single shot, 6 m | Single shot, 10 m | Not in view (video, % of all) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Equal signals | 353.1 | 0.9 | 20.4 | 6.2 | 36.7 |
| Uniform geometry | 395.3 | 1.1 | 23.1 | 7.4 | 35.6 |
| Bottleneck N3 | 904.7 | 0.8 | 31.1 | 8.6 | 28.1 |
| Bottleneck N6 | 647.0 | 0.9 | 23.9 | 7.3 | 31.8 |
| N6, demand 0.55 | 384.0 | 1.2 | 21.9 | 7.4 | 31.2 |
| N6, demand 0.45 | 145.5 | 0.8 | 16.9 | 7.6 | 33.8 |

Source: `data/outputs/v11_summary_overall.csv`. The paper reports means of per-seed values, which differ slightly.

- **Video** needs one unobstructed frame anywhere within 60 m of the stop line. This is an optimistic assumption.
- **Single shot** takes one frame at a trigger line 20 m before the stop line.
- The trigger position is critical. Under equal signals with a 6 m mast, occlusion is 4.2% with the trigger at 10 m and 26.2% at 30 m.

## Example runs (seeds 42–44)

From `data/outputs/summary_metrics.csv`, equal signals, video camera at 6 m. Percentages here are shares of **all** events.

| Run | Vehicles | Violating vehicles | Events | Event detection (%) | Occluded (%) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `clear_peak_seed_42` | 4471 | 120 | 325 | 58.77 | 0.31 |
| `clear_peak_seed_43` | 4522 | 148 | 399 | 58.65 | 0.00 |
| `clear_peak_seed_44` | 4442 | 135 | 366 | 60.66 | 0.82 |

Detection is low mainly because many violators return to a general lane before reaching the camera zone.

Per node, seed 42 (`data/outputs/by_node_metrics.csv`):

| Node | Length (m) | Events | Detected | Det. (%) | Occluded |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `N1` | 500 | 67 | 62 | 92.54 | 0 |
| `N2` | 700 | 67 | 16 | 23.88 | 0 |
| `N3` | 300 | 44 | 36 | 81.82 | 1 |
| `N4` | 600 | 49 | 21 | 42.86 | 0 |
| `N5` | 450 | 33 | 21 | 63.64 | 0 |
| `N6` | 550 | 37 | 18 | 48.65 | 0 |
| `N7` | 400 | 28 | 17 | 60.71 | 0 |

Single runs are noisy. Draw conclusions from the 30-seed tables.

## Model

- **Road:** two general lanes and one kerbside bus lane, all in the same direction.
- **Signals:** 90 s cycle, 55 s green, synchronised. A bottleneck has 35 s green.
- **Motion:** Intelligent Driver Model, real vehicle lengths, no overlapping.
- **Violations:** `BUS_LANE_RIDE`, `RED_LIGHT_BUS_LANE_ESCAPE` (passing a standing queue via lane A during red, without running the light) and `FAKE_RIGHT_TURN`.
- **Box blocking:** a vehicle stands in the junction while its own signal is red.
- **Camera:** line of sight in 3D from a mast to the front plate; read probability 0.94.

No parameter is calibrated against field data. Event counts are not predictions.

**Not modelled:** the opposite direction, side streets and cross traffic, pedestrians, bus stops, weather, incidents, emergency and police vehicles. Some of these appear in the animation but not in the engine.

## Requirements

- Python 3.11 or newer
- `pygame` for the visualisers
- `numpy`, `imageio`, `imageio-ffmpeg` for MP4 recording
- `pandas` for `analyze_qadalys.py`

```bash
pip install pygame numpy imageio imageio-ffmpeg pandas
```

## Usage

Run from the repository root.

```bash
python scripts/run_batch.py                  # seeds 42-44
python src/analysis/metrics.py               # summary and per-node metrics
python scripts/run_batch.py --experiments    # 6 scenarios x 30 seeds, about 25 min
python scripts/paper_stats.py                # statistics in the paper, about 40 min
```

Visualisers:

```bash
python scripts/watch_run.py
python src/viz/sketch_replay.py data/outputs/clear_peak_seed_42
```

**Reproducibility:** seeds are fixed, but exact counts can differ between machines. The committed files for seeds 43 and 44 differ from a run on Linux with Python 3.12. Floating-point differences between platforms are the likely cause, though this has not been verified.

## What was wrong in v1

- Vehicles did not interact and drove through one another.
- The occlusion peak at N5–N6 was an artefact; changing only the segment geometry moved it.
- Red-light escapes could never be occluded, and the vehicle did not move.
- `FAKE_RIGHT_TURN` was a random label with no manoeuvre.
- Detection of about 92% came mainly from the assumed 0.94 read probability.
- The last interval of the timeline table was 30 minutes, the others 15.

## Papers

- **Current (v1.1):** [doi.org/10.13140/RG.2.2.10013.96484](https://doi.org/10.13140/RG.2.2.10013.96484)
- **Superseded (v1):** [doi.org/10.13140/RG.2.2.36818.18885](https://doi.org/10.13140/RG.2.2.36818.18885). An early, unsuccessful version, kept for transparency. Please do not cite its results.

## Related work

- [Qoyanshyq](https://github.com/AlibekBekzhigitov/Qoyanshyq): preprints [10.13140/RG.2.2.33086.24640](https://doi.org/10.13140/RG.2.2.33086.24640) and [10.13140/RG.2.2.19446.56641](https://doi.org/10.13140/RG.2.2.19446.56641)
- [QASH Engine](https://github.com/AlibekBekzhigitov/Urban-Evasion-Simulation): preprint [10.13140/RG.2.2.20347.68646](https://doi.org/10.13140/RG.2.2.20347.68646)
