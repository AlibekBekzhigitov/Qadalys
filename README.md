# Qadalys — Urban Traffic & Bus-Lane Violation Simulation

Multi-agent urban traffic simulation and `pygame` replay visualizer modeling intersection congestion, dedicated bus-lane (`A`-lane) violations, pedestrian crossings, and bus occlusion events across a 7-intersection corridor (`N1`–`N7`).

## Demo

<!-- Drag and drop sketch_replay.mp4 (or demo.gif) right here in the GitHub editor -->
_Video replay placeholder: `data/outputs/clear_peak_seed_42/sketch_replay.mp4`_

## Simulation Summary Metrics

Results across 3 random seeds from `summary_metrics.csv`:

| Run | Vehicles | Flagged Viol. Vehicles | Detected Vehicles | Vehicle Recall (%) | Total Events (`e`) | Event Detection (%) | Occluded Events (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `clear_peak_seed_42` | 3160 | 832 | 824 | 99.04% | 4443 | 91.69% | 1.89% |
| `clear_peak_seed_43` | 3215 | 855 | 848 | 99.18% | 4914 | 92.59% | 1.34% |
| `clear_peak_seed_44` | 3095 | 775 | 765 | 98.71% | 4266 | 92.08% | 1.71% |

## Per-Node Breakdown (`clear_peak_seed_42`)

Data from `by_node_metrics.csv`:

| Node | Length (m) | Unique Veh | Total Events (`e`) | Events / Veh | Detected | Det. (%) | Occluded (`o`) | Occ. (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `N1` | 500 | 146 | 148 | 1.01 | 136 | 91.89% | 0 | 0.00% |
| `N2` | 700 | 377 | 451 | 1.20 | 417 | 92.46% | 0 | 0.00% |
| `N3` | 300 | 503 | 696 | 1.38 | 647 | 92.96% | 6 | 0.86% |
| `N4` | 600 | 464 | 694 | 1.50 | 647 | 93.23% | 5 | 0.72% |
| `N5` | 450 | 514 | 805 | 1.57 | 718 | 89.19% | 35 | **4.35%** |
| `N6` | 550 | 521 | 808 | 1.55 | 736 | 91.09% | 28 | **3.47%** |
| `N7` | 400 | 529 | 841 | 1.59 | 773 | 91.91% | 10 | 1.19% |

> Peak bus-occlusion rate occurs at **`N5` (4.35%)** and **`N6` (3.47%)**, matching the primary congestion zone in the corridor.

## Corridor Overview

* **Main corridor (`H`):** 4 lanes — 2 westbound general lanes, 1 eastbound general lane, and 1 eastbound dedicated bus lane (`A`).
* **Cross streets (`V`):** 7 signalized intersections (`N1`–`N7`), each with 2-way traffic and 4 zebra crossings.
* **Tracked events:**
  * `CAR` vehicles illegally entering/exiting the dedicated `A` bus lane during peak congestion.
  * `occluded_by_bus` events where a bus (`B`) visually blocks a violating car from intersection detection.
  * Signalized pedestrian crossing phases and vehicle yield behavior.

## Requirements

* Python 3.10+ (tested on Python 3.13)
* `pygame`
* Optional (for MP4 recording): `numpy`, `imageio`, `imageio-ffmpeg`

```bash
pip install pygame numpy imageio imageio-ffmpeg
