# src/qadalys/engine/step.py
import random
from domain.codes import Phase, ViolationCode, VehicleClass
from domain.entities import FrameSnapshot, SegmentSpec, Vehicle, ViolationRecord
from engine.timeline import demand_multiplier, format_clock_1730, get_phase


class CorridorEngine:
    def __init__(self, run_id: str, seed: int, config: dict):
        self.run_id = run_id
        self.seed = seed
        self.cfg = config
        self.rng = random.Random(seed)
        self.segments = [SegmentSpec(**s) for s in config["segments"]]
        self.vehicles: dict[str, Vehicle] = {}
        self.violations: list[ViolationRecord] = []
        self.t_s = 0.0
        self._seq = 0

    def _next_id(self) -> str:
        self._seq += 1
        return f"Q{self.seed}_{self._seq:06d}"

    def _pick_class(self, phase: Phase) -> VehicleClass:
        r = self.rng.random()
        em_prob = (self.cfg["emergency"]["spawn_prob_per_min"] / 60.0) * self.cfg["dt_s"]
        if r < em_prob:
            return VehicleClass.EMERGENCY
        if r < em_prob + 0.06:
            return VehicleClass.BUS
        if r < em_prob + 0.14:
            return VehicleClass.TRUCK
        if r < em_prob + 0.20:
            return VehicleClass.MOTO
        return VehicleClass.CAR

    def _spawn_vehicles(self, phase: Phase) -> None:
        if phase == Phase.COOLDOWN and self.rng.random() > 0.25:
            return
        mult = demand_multiplier(phase)
        dt = self.cfg["dt_s"]

        # Main avenue entry
        if self.rng.random() < min(0.95, 0.45 * mult * dt):
            vc = self._pick_class(phase)
            v = Vehicle(
                veh_id=self._next_id(),
                veh_class=vc,
                origin_type="avenue",
                entry_node="START",
                spawn_time_s=self.t_s,
                phase=phase,
                lane_idx=2 if vc in {VehicleClass.BUS, VehicleClass.EMERGENCY} else self.rng.choice([0, 1]),
                patience_s=self.rng.uniform(15.0, 45.0),
            )
            self.vehicles[v.veh_id] = v

        # Yard / parking / STO inflows between nodes (clear weather only)
        for idx, seg in enumerate(self.segments):
            p_yard = (seg.yard_inflow_per_min / 60.0) * mult * dt
            if self.rng.random() < p_yard:
                vc = VehicleClass.CAR
                v = Vehicle(
                    veh_id=self._next_id(),
                    veh_class=vc,
                    origin_type=f"yard_sto_{seg.seg_id}",
                    entry_node=seg.node_id,
                    spawn_time_s=self.t_s,
                    phase=phase,
                    seg_idx=idx,
                    offset_m=self.rng.uniform(0.2, 0.7) * seg.length_m,
                    lane_idx=2 if self.rng.random() < 0.25 else 1,
                    patience_s=self.rng.uniform(15.0, 40.0),
                )
                self.vehicles[v.veh_id] = v

    def _apply_emergency_wave(self) -> None:
        radius = self.cfg["emergency"]["yield_radius_m"]
        emergencies = [v for v in self.vehicles.values() if v.veh_class == VehicleClass.EMERGENCY and v.exit_time_s is None]
        if not emergencies:
            return
        for v in self.vehicles.values():
            if v.is_exempt or v.exit_time_s is not None:
                continue
            for em in emergencies:
                if em.seg_idx == v.seg_idx and abs(em.offset_m - v.offset_m) <= radius:
                    v.yield_timer_s = max(v.yield_timer_s, 4.0)
                    if v.lane_idx == 2:
                        v.lane_idx = 1

    def _emit_violation(self, v: Vehicle, seg: SegmentSpec, code: ViolationCode, occluded: bool) -> None:
        if v.is_exempt or v.yield_timer_s > 0.0:
            return
        v.had_violation = True
        read_prob = self.cfg["camera"]["base_read_prob"]
        detected = False if occluded else (self.rng.random() < read_prob)
        self.violations.append(
            ViolationRecord(
                run_id=self.run_id,
                seed=self.seed,
                veh_id=v.veh_id,
                veh_class=v.veh_class.value,
                timestamp_s=self.t_s,
                sim_clock=format_clock_1730(self.t_s),
                seg_id=seg.seg_id,
                node_id=seg.node_id,
                offset_m=round(v.offset_m, 1),
                camera_id=f"CAM_{seg.node_id}",
                code=code.value,
                streak_len=v.bus_streak,
                detected_by_camera=detected,
                occluded_by_bus=occluded,
            )
        )

    def step(self) -> FrameSnapshot:
        dt = self.cfg["dt_s"]
        phase = get_phase(self.t_s, self.cfg["timeline"])
        clock = format_clock_1730(self.t_s)

        self._spawn_vehicles(phase)
        self._apply_emergency_wave()

        red_light = (int(self.t_s) % 90) < 35
        active_buses = [v for v in self.vehicles.values() if v.veh_class == VehicleClass.BUS and v.exit_time_s is None]

        for v in list(self.vehicles.values()):
            if v.exit_time_s is not None:
                continue
            seg = self.segments[v.seg_idx]
            if v.yield_timer_s > 0:
                v.yield_timer_s = max(0.0, v.yield_timer_s - dt)

            # Simple congestion speed modulated by heterogeneous segment length
            length_factor = min(1.25, max(0.65, seg.length_m / 500.0))
            congestion_drag = 0.45 if (phase == Phase.PEAK and v.lane_idx < 2) else 0.95
            speed = (16.0 if v.veh_class == VehicleClass.EMERGENCY else 8.5) * congestion_drag * length_factor

            if red_light and v.offset_m > seg.length_m - 25.0 and v.veh_class != VehicleClass.EMERGENCY:
                v.speed_mps = 0.0
                v.stopped_s += dt
                if not v.is_exempt and v.yield_timer_s == 0.0 and v.stopped_s > v.patience_s:
                    if self.rng.random() < 0.08:
                        v.lane_idx = 2
                        v.bus_streak += 1
                        v.stopped_s = 0.0
                        self._emit_violation(v, seg, ViolationCode.RED_LIGHT_BUS_LANE_ESCAPE, occluded=False)
            else:
                v.speed_mps = speed
                v.stopped_s = 0.0
                v.offset_m += speed * dt

            # Bus lane behavior & camera occlusion check at node
            if v.lane_idx == 2 and not v.is_exempt and v.yield_timer_s == 0.0:
                turn_window = min(80.0, 0.25 * seg.length_m)
                if v.offset_m < seg.length_m - turn_window and self.rng.random() < 0.015:
                    v.bus_streak += 1
                    occluded = any(
                        b.seg_idx == v.seg_idx and b.lane_idx == 2 and 0 < (b.offset_m - v.offset_m) <= self.cfg["camera"]["tailgate_gap_m"]
                        for b in active_buses
                    )
                    code = ViolationCode.FAKE_RIGHT_TURN if self.rng.random() < 0.35 else ViolationCode.BUS_LANE_RIDE
                    self._emit_violation(v, seg, code, occluded=occluded)
            else:
                v.bus_streak = 0

            # Advance across heterogeneous segments
            if v.offset_m >= seg.length_m:
                v.offset_m -= seg.length_m
                v.seg_idx += 1
                if v.seg_idx >= len(self.segments):
                    v.exit_time_s = self.t_s

        self.t_s += dt
        snap_vehicles = [
            {
                "veh_id": v.veh_id,
                "veh_class": v.veh_class.value,
                "seg_id": self.segments[v.seg_idx].seg_id,
                "offset_ratio": v.offset_m / self.segments[v.seg_idx].length_m,
                "lane_idx": v.lane_idx,
                "had_violation": v.had_violation,
            }
            for v in self.vehicles.values()
            if v.exit_time_s is None
        ]
        snap_cams = [{"node_id": s.node_id, "seg_id": s.seg_id} for s in self.segments]
        return FrameSnapshot(sim_clock=clock, phase=phase.value, vehicles=snap_vehicles, cameras=snap_cams)
