# src/engine/step.py
"""Qadalys v1.1: car following (IDM), geometric camera occlusion, violations as lane changes.

x = front bumper along the corridor (m). Lanes 0,1 general; lane 2 = bus lane A (kerbside).
All parameters come from config/Scenarios/*.json and are uncalibrated assumptions.
"""
import random
from bisect import bisect_right
from dataclasses import dataclass, fields

from domain.codes import Phase, VehicleClass
from domain.entities import Vehicle, ViolationRecord
from engine.timeline import demand_multiplier, format_clock_1730, get_phase

A = 2                                   # bus lane index
LANE_Y = {0: 7.0, 1: 3.5, 2: 0.0}       # lateral centre of each lane, m
DIMS = {"car": (4.5, 1.8, 1.5), "moto": (2.0, 0.8, 1.4),
        "truck": (8.0, 2.5, 3.2), "bus": (12.0, 2.55, 3.0)}   # length, width, height
MIX = (("bus", .06), ("truck", .08), ("moto", .06), ("car", .80))


@dataclass
class Config:
    lengths: tuple = (500, 700, 300, 600, 450, 550, 400)
    yards_per_min: tuple = (.6, .9, .4, .7, .5, .6, .3)
    greens: tuple = (55,) * 7
    cycle: int = 90
    warmup_end_s: int = 900
    pre_peak_end_s: int = 1800
    peak_end_s: int = 5400
    demand_veh_s: float = 0.45
    demand_scale: float = 1.0
    dt: float = 0.5
    duration_s: int = 7200
    turn_share: float = 0.08            # share leaving (right turn) at each node
    pocket_m: float = 80.0
    box_m: float = 20.0
    aggressive_share: float = 0.20
    enter_rate: float = 0.04            # 1/s, queued aggressive driver taking lane A
    stay_mean_s: float = 30.0
    box_ignore_p: float = 0.5           # aggressive driver ignores "keep clear"
    view_m: float = 60.0                # camera reads plates this far before the stop line
    cam_back_m: float = 10.0            # camera pole beyond the stop line
    cam_y: float = -2.0                 # kerb side
    # camera variants, all evaluated on identical traffic: (name, mast height, mode)
    # "video": any clear frame inside the view zone; "shot": one frame at the trigger line
    cameras: tuple = (("video_6m", 6.0, "video"), ("video_10m", 10.0, "video"),
                      ("shot_6m", 6.0, "shot"), ("shot_10m", 10.0, "shot"))
    trigger_m: float = 20.0             # trigger line, metres before the stop line
    read_prob: float = 0.94

    @property
    def timeline(self):
        return {"warmup_end_s": self.warmup_end_s, "pre_peak_end_s": self.pre_peak_end_s,
                "peak_end_s": self.peak_end_s}

    @classmethod
    def from_json(cls, cfg, **overrides):
        seg, tl = cfg["segments"], cfg["timeline"]
        kw = {f.name: cfg["model"][f.name] for f in fields(cls) if f.name in cfg["model"]}
        kw.update(
            lengths=tuple(s["length_m"] for s in seg),
            yards_per_min=tuple(s["yard_inflow_per_min"] for s in seg),
            greens=tuple(s["green_s"] for s in seg),
            cameras=tuple(tuple(c) for c in cfg["camera"]["variants"]),
            read_prob=cfg["camera"]["base_read_prob"],
            dt=cfg["dt_s"], duration_s=tl["end_s"], warmup_end_s=tl["warmup_end_s"],
            pre_peak_end_s=tl["pre_peak_end_s"], peak_end_s=tl["peak_end_s"])
        kw.update(overrides)
        return cls(**kw)


class Veh:
    __slots__ = ("id", "cls", "L", "W", "H", "x", "v", "lane", "v0", "aggr", "patience",
                 "slow_s", "seg", "turn", "rec", "stay", "box_seg", "ignore", "lc_cool")

    def __init__(self, vid, cls, x, lane, v0, aggr, patience):
        self.id, self.cls, self.x, self.lane = vid, cls, x, lane
        self.L, self.W, self.H = DIMS[cls]
        self.v, self.v0, self.aggr, self.patience = 0.0, v0, aggr, patience
        self.slow_s = self.stay = self.lc_cool = 0.0
        self.seg, self.turn, self.rec, self.box_seg, self.ignore = -1, False, None, -1, False


def line_blocked(cam, target, box):
    """Slab test: does the segment camera->target cross the axis-aligned box?"""
    t0, t1 = 0.0, 1.0
    for axis in range(3):
        o, d = cam[axis], target[axis] - cam[axis]
        lo, hi = box[axis]
        if abs(d) < 1e-9:
            if o < lo or o > hi:
                return False
            continue
        a, b = (lo - o) / d, (hi - o) / d
        if a > b:
            a, b = b, a
        t0, t1 = max(t0, a), min(t1, b)
        if t0 > t1:
            return False
    return True


class Engine:
    def __init__(self, cfg: Config, seed: int):
        self.c = cfg
        # separate streams: camera noise must never perturb traffic
        self.r_dem = random.Random(seed * 7 + 1)
        self.r_beh = random.Random(seed * 7 + 2)
        self.r_cam = random.Random(seed * 7 + 3)
        self.stops, s = [], 0
        for L in cfg.lengths:
            s += L
            self.stops.append(float(s))
        self.end = self.stops[-1] + cfg.box_m
        self.lanes = [[], [], []]       # each sorted by x, ascending
        self.entry_q = []
        self.t, self.n = 0.0, 0
        self.events, self.box_events = [], []
        self.served = 0
        self.speed_sum = [0.0] * 7
        self.speed_n = [0] * 7

    def on_placed(self, v):
        pass

    def on_exit(self, v):
        pass

    # ---------- demand ----------
    def phase_mult(self):
        return demand_multiplier(get_phase(self.t, self.c.timeline))

    def new_vehicle(self, cls, x, lane):
        r = self.r_dem
        self.n += 1
        v0 = r.uniform(11.0, 15.0) if cls != "bus" else r.uniform(10.0, 12.0)
        aggr = cls != "bus" and r.random() < self.c.aggressive_share
        return Veh(self.n, cls, x, lane, v0, aggr, r.uniform(10.0, 40.0))

    def fits(self, lane, veh, x):
        """Index at which veh can be placed at x in lane, or None."""
        arr = self.lanes[lane]
        i = bisect_right(arr, x, key=lambda o: o.x)
        if i < len(arr):
            gap = arr[i].x - arr[i].L - x
            closing = max(0.0, veh.v - arr[i].v)
            if gap < 1.0 or closing ** 2 / 12.0 > gap - 1.0:
                return None
        if i > 0:
            f = arr[i - 1]
            gap = x - veh.L - f.x
            if gap < 1.0 + 0.6 * f.v or (f.v - veh.v) > 0 and (f.v - veh.v) ** 2 / 8.0 > gap - 1.0:
                return None
        return i

    def place(self, veh, lane, i):
        veh.lane = lane
        self.lanes[lane].insert(i, veh)
        self.on_placed(veh)

    def spawn(self):
        c, r, dt = self.c, self.r_dem, self.c.dt
        mult = self.phase_mult() * c.demand_scale
        if r.random() < c.demand_veh_s * mult * dt:
            u, acc = r.random(), 0.0
            for cls, p in MIX:
                acc += p
                if u < acc:
                    break
            self.entry_q.append(self.new_vehicle(cls, 0.0, A if cls == "bus" else r.randrange(2)))
        waiting = []
        for v in self.entry_q:
            v.v = 6.0
            i = self.fits(v.lane, v, v.x)
            if i is None:
                waiting.append(v)
            else:
                self.place(v, v.lane, i)
        self.entry_q = waiting
        for k, rate in enumerate(c.yards_per_min):
            if r.random() < rate / 60.0 * mult * dt:
                x = (self.stops[k - 1] if k else 0.0) + r.uniform(.2, .7) * c.lengths[k]
                v = self.new_vehicle("car", x, 1)
                i = self.fits(1, v, x)
                if i is not None:       # otherwise the driver stays in the yard
                    self.place(v, 1, i)

    # ---------- behaviour ----------
    def red(self, k):
        return (self.t % self.c.cycle) >= self.c.greens[k]

    def move_to(self, v, lane):
        i = self.fits(lane, v, v.x)
        if i is None:
            return False
        self.lanes[v.lane].remove(v)
        self.place(v, lane, i)
        v.lc_cool = 4.0
        return True

    def open_record(self, v, k, code):
        v.rec = {"x": v.x, "veh": v.id, "cls": v.cls, "node": k, "code": code, "t": self.t,
                 "passed": self.stops[k] - v.x <= self.c.trigger_m,
                 "seen": [False] * len(self.c.cameras), "clear": [False] * len(self.c.cameras),
                 "bus_block": [False] * len(self.c.cameras)}

    def close_record(self, v):
        rec, v.rec = v.rec, None
        u = self.r_cam.random()         # same draw for every camera variant
        rec["outcome"] = [
            "not_in_view" if not seen else
            "occluded" if not clear else
            "read_error" if u >= self.c.read_prob else "detected"
            for seen, clear in zip(rec["seen"], rec["clear"])]
        self.events.append(rec)

    def behave(self):
        c, r, dt = self.c, self.r_beh, self.c.dt
        everyone = [v for lane in self.lanes for v in lane]
        for v in everyone:
            k = bisect_right(self.stops, v.x - 1e-6)    # node ahead
            if k >= 7:
                continue
            stop = self.stops[k]
            if k != v.seg:                              # new segment
                if v.rec:
                    self.close_record(v)
                v.seg = k
                v.turn = v.cls != "bus" and r.random() < c.turn_share
                v.ignore = v.aggr and r.random() < c.box_ignore_p
                if v.lane == A and v.cls != "bus":
                    self.open_record(v, k, "BUS_LANE_RIDE")
            v.lc_cool = max(0.0, v.lc_cool - dt)
            v.slow_s = v.slow_s + dt if v.v < 2.0 else 0.0
            if v.cls == "bus":
                continue
            pocket = stop - v.x <= c.pocket_m
            if v.lane == A:
                if v.turn and pocket:
                    continue                            # legal right turn
                v.stay -= dt
                if v.stay <= 0 and v.lc_cool == 0:
                    if self.move_to(v, 1) and v.rec:
                        self.close_record(v)
                continue
            if v.lc_cool:
                continue
            if v.turn and pocket:
                if v.lane == 1:
                    self.move_to(v, A)
                else:
                    self.move_to(v, 1)
                continue
            if v.aggr and v.slow_s > v.patience and r.random() < c.enter_rate * dt:
                was_stopped = v.v < 1.0
                if v.lane == 0:
                    self.move_to(v, 1)                  # work towards the kerb first
                elif self.move_to(v, A):
                    v.stay = r.expovariate(1.0 / c.stay_mean_s)
                    code = ("FAKE_RIGHT_TURN" if pocket else
                            "RED_LIGHT_BUS_LANE_ESCAPE" if self.red(k) and was_stopped else "BUS_LANE_RIDE")
                    self.open_record(v, k, code)
                continue
            if r.random() < 0.1 * dt:                   # ordinary 0<->1 lane choice
                other = 1 - v.lane
                if self.gap_ahead(other, v) > self.gap_ahead(v.lane, v) + 25.0:
                    self.move_to(v, other)

    def gap_ahead(self, lane, v):
        arr = self.lanes[lane]
        i = bisect_right(arr, v.x, key=lambda o: o.x)
        return arr[i].x - arr[i].L - v.x if i < len(arr) else 500.0

    # ---------- car following (IDM, ballistic update, no overlap) ----------
    def move(self):
        c, dt = self.c, self.c.dt
        for arr in self.lanes:
            lead = None
            for j in range(len(arr) - 1, -1, -1):
                v = arr[j]
                gap, lv = 1e9, 0.0
                if lead is not None:
                    gap, lv = lead.x - lead.L - v.x, lead.v
                k = bisect_right(self.stops, v.x - 1e-6)
                if k < 7:
                    d = self.stops[k] - v.x
                    hold = False
                    if self.red(k):
                        hold = v.v * v.v / 9.0 <= d + 0.5
                    elif d < 40 and not v.ignore and lead is not None and not (v.turn):
                        room = lead.x - lead.L - (self.stops[k] + c.box_m)
                        hold = room < v.L + 2.0 and lead.v < 3.0 and v.v * v.v / 9.0 <= d + 0.5
                    if hold and d + 1.0 < gap:
                        gap, lv = d + 1.0, 0.0          # virtual obstacle at stop line
                s_star = 2.0 + max(0.0, v.v * 1.2 + v.v * (v.v - lv) / 4.9)
                acc = 1.5 * (1.0 - (v.v / v.v0) ** 4 - (s_star / max(gap, 0.5)) ** 2)
                acc = max(acc, -8.0)
                nv = max(0.0, v.v + acc * dt)
                nx = v.x + 0.5 * (v.v + nv) * dt
                if lead is not None:
                    limit = lead.x - lead.L - 0.5
                    if nx > limit:
                        nx = max(v.x, limit)
                        nv = min(nv, lead.v)
                v.x, v.v = nx, nv
                lead = v

    # ---------- exits, camera, box blocking ----------
    def observe(self):
        c = self.c
        for li, arr in enumerate(self.lanes):
            keep = []
            for v in arr:
                k = v.seg
                if v.x >= self.end or (v.turn and k >= 0 and v.x >= self.stops[k]):
                    if v.rec:
                        self.close_record(v)
                    self.served += 1
                    self.on_exit(v)
                else:
                    keep.append(v)
            self.lanes[li] = keep
        arr = self.lanes[A]
        for i, v in enumerate(arr):
            if not v.rec:
                continue
            rec = v.rec
            stop = self.stops[rec["node"]]
            d = stop - v.x
            trigger = not rec["passed"] and d <= c.trigger_m
            rec["passed"] = rec["passed"] or trigger
            if not (0.0 <= d <= c.view_m):
                continue
            xc = stop + c.cam_back_m
            plate = (v.x, LANE_Y[A], 0.6)
            boxes = []
            for o in arr[i + 1:]:
                if o.x - o.L >= xc:
                    break
                boxes.append((o.cls, ((o.x - o.L, o.x), (-o.W / 2, o.W / 2), (0.0, o.H))))
            for n, (_, H, mode) in enumerate(c.cameras):
                if rec["clear"][n] or (mode == "shot" and not trigger):
                    continue
                rec["seen"][n] = True
                blockers = [cls for cls, b in boxes if line_blocked((xc, c.cam_y, H), plate, b)]
                if not blockers:
                    rec["clear"][n] = True
                elif "bus" in blockers:
                    rec["bus_block"][n] = True
        for lane in self.lanes:
            for v in lane:
                k = bisect_right(self.stops, v.x - 1e-6) - 1    # last node passed
                if k >= 0 and v.box_seg != k and v.v < 0.5 and self.red(k) \
                        and v.x - v.L < self.stops[k] + c.box_m and v.x > self.stops[k] + 0.5:
                    v.box_seg = k
                    self.box_events.append({"veh": v.id, "cls": v.cls, "node": k, "t": self.t})
                nk = k + 1
                if nk < 7 and int(self.t / c.dt) % 10 == 0 and v.lane != A:
                    self.speed_sum[nk] += v.v
                    self.speed_n[nk] += 1

    def step(self):
        self.spawn()
        self.behave()
        self.move()
        self.observe()
        self.t += self.c.dt

    def run(self):
        for _ in range(int(self.c.duration_s / self.c.dt)):
            self.step()
        for v in self.lanes[A]:
            if v.rec:
                self.close_record(v)
        return self


class CorridorEngine(Engine):
    """Keeps the v1 interface: .vehicles and .violations feed storage/exporter.py unchanged."""

    def __init__(self, run_id: str, seed: int, config):
        cfg = config if isinstance(config, Config) else Config.from_json(config)
        super().__init__(cfg, seed)
        self.run_id, self.seed = run_id, seed
        self.vehicles: dict[str, Vehicle] = {}
        self.violations: list[ViolationRecord] = []

    def _vid(self, n: int) -> str:
        return f"Q{self.seed}_{n:06d}"

    def on_placed(self, v):
        vid = self._vid(v.id)
        if vid in self.vehicles:            # a lane change, not a new vehicle
            return
        k = min(bisect_right(self.stops, v.x), 6)
        yard = v.x > 0.0
        self.vehicles[vid] = Vehicle(
            veh_id=vid, veh_class=VehicleClass(v.cls),
            origin_type=f"yard_sto_S{k + 1}" if yard else "avenue",
            entry_node=f"N{k + 1}" if yard else "START",
            spawn_time_s=self.t, phase=get_phase(self.t, self.c.timeline))

    def on_exit(self, v):
        self.vehicles[self._vid(v.id)].exit_time_s = self.t

    def close_record(self, v):
        super().close_record(v)
        ev = self.events[-1]
        k, vid = ev["node"], self._vid(ev["veh"])
        out = {name: ev["outcome"][n] for n, (name, _, _) in enumerate(self.c.cameras)}
        self.vehicles[vid].had_violation = True
        self.violations.append(ViolationRecord(
            run_id=self.run_id, seed=self.seed, veh_id=vid, veh_class=ev["cls"],
            timestamp_s=ev["t"], sim_clock=format_clock_1730(ev["t"]),
            seg_id=f"S{k + 1}", node_id=f"N{k + 1}",
            offset_m=round(ev["x"] - (self.stops[k - 1] if k else 0.0), 1),
            camera_id=f"CAM_N{k + 1}", code=ev["code"], streak_len=1,
            detected_by_camera=ev["outcome"][0] == "detected",
            occluded_by_bus=ev["outcome"][0] == "occluded" and ev["bus_block"][0],
            **{f"outcome_{name}": o for name, o in out.items()}))

    def run(self):
        super().run()
        self.violations.sort(key=lambda r: r.timestamp_s)
        return self
