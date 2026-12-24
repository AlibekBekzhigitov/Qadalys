Qadalys — Urban Traffic & Bus-Lane Violation Simulation

Qadalys is a 2D urban traffic corridor simulation (7 intersections N1–N7) featuring a dedicated bus lane (A), mixed traffic (buses, trucks, and passenger cars), pedestrian crossings, and real-time visualization of congestion and lane violations.

The project is built to analyze how dense traffic and visual occlusion by buses affect the detection of bus-lane (A) violations.

Demo & Visualization



You can watch the simulation recording locally or embed it in the repository as a GIF / MP4 link (*.mp4 files are excluded in .gitignore to keep the repository lightweight). To embed a video directly in the GitHub README, drag and drop a short .mp4 (under 10 MB) into the GitHub README.md web editor, and it will automatically generate a playable link.

Key Results & Metrics (clear_peak_seed_42)

Summary data from the baseline run data/outputs/clear_peak_seed_42:

Node

Violations (e)

Occluded by Bus (o)

Notes

N1

140

0

Free-flow entry

N2

451

0

Moderate traffic

N3

696

6

Density buildup begins

N4

694

5

Congestion boundary

N5

805

15

Congestion hotspot (jam)

N6

800

20

Peak occlusion (occluded_by_bus)

N7

841

10

Corridor exit

Total

4,443

56

Based on violations.csv

(If you have additional metrics from other seeds or tables—such as average speed or throughput—feel free to add rows to this table.)

Simulation Features

Corridor N1–N7: A 4-lane main avenue (2 westbound general lanes <-, 1 eastbound general lane ->, and 1 dedicated eastbound bus lane A) intersected by 7 side streets (V).

Vehicle Types:

B — Buses (yellow, traveling in bus lane A);

T — Trucks (purple);

CAR — Passenger cars (blue; during congestion, a fraction of cars violate lane rules by merging into lane A).

Pedestrians & Traffic Signals: Independent signal phases for the main avenue and side streets, with shorter green phases at congestion hotspots (N5–N6).

Occlusion Visualization (occluded_by_bus): Vehicles blocked from camera view by a bus are highlighted in orange.

Video Export: Built-in MP4 recording via imageio-ffmpeg.

Project Structure

Qadalys/
├── src/
│   └── viz/
│       └── sketch_replay.py   # Pygame visualizer and 2D corridor simulation
├── data/
│   └── outputs/
│       └── clear_peak_seed_42/
│           └── violations.csv # Violation and occlusion logs per node
├── .gitignore
└── README.md

Installation & Usage

1. Clone and set up a virtual environment

git clone https://github.com/AlibekBekzhigitov/Qadalys.git
cd Qadalys
python3 -m venv .venv
source .venv/bin/activate

2. Install dependencies

pip install pygame numpy imageio imageio-ffmpeg

3. Run the replay visualizer

python3 src/viz/sketch_replay.py data/outputs/clear_peak_seed_42

4. Record video (MP4)

python3 src/viz/sketch_replay.py data/outputs/clear_peak_seed_42 --record out.mp4

Interactive Controls

SPACE — Pause / Resume

1 / 2 / 3 — Simulation speed (1x, 2x, 3x)

R — Start / Stop MP4 recording

Q / ESC — Quit
