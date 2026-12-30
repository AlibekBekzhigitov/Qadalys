# src/qadalys/domain/entities.py
from dataclasses import dataclass, field
from domain.codes import Phase, VehicleClass


@dataclass(frozen=True)
class SegmentSpec:
    seg_id: str
    length_m: float
    node_id: str
    road_type: str
    yard_inflow_per_min: float


@dataclass
class Vehicle:
    veh_id: str
    veh_class: VehicleClass
    origin_type: str
    entry_node: str
    spawn_time_s: float
    phase: Phase
    seg_idx: int = 0
    offset_m: float = 0.0
    lane_idx: int = 0              # 0: gen_left, 1: gen_right, 2: bus_lane
    speed_mps: float = 8.0
    patience_s: float = 25.0
    stopped_s: float = 0.0
    bus_streak: int = 0
    had_violation: bool = False
    yield_timer_s: float = 0.0
    exit_time_s: float | None = None

    @property
    def is_exempt(self) -> bool:
        return self.veh_class in {VehicleClass.BUS, VehicleClass.EMERGENCY}


@dataclass(frozen=True)
class ViolationRecord:
    run_id: str
    seed: int
    veh_id: str
    veh_class: str
    timestamp_s: float
    sim_clock: str
    seg_id: str
    node_id: str
    offset_m: float
    camera_id: str
    code: str
    streak_len: int
    detected_by_camera: bool
    occluded_by_bus: bool
    outcome_video_6m: str = ""
    outcome_video_10m: str = ""
    outcome_shot_6m: str = ""
    outcome_shot_10m: str = ""


@dataclass(frozen=True)
class FrameSnapshot:
    sim_clock: str
    phase: str
    vehicles: list[dict]
    cameras: list[dict]

    

