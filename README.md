# Qadalys — Urban Traffic & Bus-Lane Violation Simulation

Multi-agent urban traffic simulation and `pygame` replay visualizer modeling intersection congestion, dedicated bus-lane (`A`-lane) violations, pedestrian crossings, and bus occlusion events across a 7-intersection corridor (`N1`–`N7`).

## Demo

<!-- Drag and drop your short .mp4 or .gif here directly in the GitHub editor -->
_Video replay placeholder: `sketch_replay.mp4`_

## Corridor Overview

* **Main corridor (`H`):** 4 lanes — 2 westbound general lanes, 1 eastbound general lane, and 1 eastbound dedicated bus lane (`A`).
* **Cross streets (`V`):** 7 signalized intersections (`N1`–`N7`), each with 2-way traffic and 4 zebra crossings.
* **Congestion window:** Primary bottleneck concentrated around `N4`–`N6` (hotspot nodes: `N5`, `N6`).
* **Tracked events:**
  * `CAR` vehicles illegally entering/exiting the dedicated `A` bus lane during peak congestion.
  * `occluded_by_bus` events where a bus (`B`) visually blocks a violating car from intersection detection.
  * Signalized pedestrian crossing phases and vehicle yield behavior.

## Simulation Output & Metrics

Example summary from `data/outputs/clear_peak_seed_42/violations.csv`:

| Node | Total Violations (`e`) | Occluded by Bus (`o`) | Notes |
| :--- | :---: | :---: | :--- |
| `N1` | _—_ | _—_ | Corridor entry |
| `N2` | _—_ | _—_ | Normal flow |
| `N3` | _—_ | _—_ | Normal flow |
| `N4` | _—_ | _—_ | Congestion buildup |
| `N5` | _—_ | _—_ | **Hotspot (jam zone)** |
| `N6` | _—_ | _—_ | **Hotspot (jam zone)** |
| `N7` | _—_ | _—_ | Corridor exit |
| **Total** | **4443** | _—_ | Replace with exact counts from your CSV |

> *Tip:* Fill in the exact per-node `e` and `o` counts shown at the bottom of each intersection in the replay (or exported from `violations.csv`).

## Project Structure

```text
Qadalys/
├── data/
│   └── outputs/
│       └── clear_peak_seed_42/
│           └── violations.csv
├── scripts/
│   └── replay_qadalys.py
├── src/
│   └── viz/
│       └── sketch_replay.py
├── .gitignore
└── README.md

