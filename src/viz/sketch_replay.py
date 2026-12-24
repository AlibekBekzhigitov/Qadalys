import argparse
import csv
import math
import random
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
import pygame

WIDTH, HEIGHT = 1480, 920
FPS = 60

BG = (18, 21, 27)
GRID = (25, 30, 39)
BLOCK = (30, 35, 45)
ROAD = (44, 50, 62)
BUS_LANE = (74, 58, 34)
MEDIAN = (78, 86, 102)
MARK = (142, 152, 172)
CROSS_BG = (56, 62, 74)
ZEBRA = (228, 234, 242)
PED_WAIT = (250, 204, 21)
PED_WALK = (255, 255, 255)
TEXT = (238, 242, 248)
MUTED = (154, 164, 182)

KIND_CFG = {
    "B": {"len": 44.0, "w": 15.0, "vmax": 48.0, "accel": 24.0, "color": (234, 179, 8)},
    "T": {"len": 34.0, "w": 14.0, "vmax": 40.0, "accel": 20.0, "color": (168, 85, 247)},
    "CAR": {"len": 19.0, "w": 11.0, "vmax": 64.0, "accel": 36.0, "color": (59, 130, 246)},
}

CORRIDOR_Y = 324
CORRIDOR_H = 168
CROSS_X = [175, 355, 535, 715, 895, 1075, 1255]
NODE_NAMES = ["N1", "N2", "N3", "N4", "N5", "N6", "N7"]
STREET_W = 68

MAIN_Y = [CORRIDOR_Y + 20, CORRIDOR_Y + 54, CORRIDOR_Y + 114, CORRIDOR_Y + 148]
MAIN_DIR = [-1.0, -1.0, 1.0, 1.0]
BUS_LANE_IDX = 3
MIN_GAP = 10.0


@dataclass
class Veh:
    vid: int
    kind: str
    road: str          # "H" | "V"
    node_idx: int
    lane: int
    pos: float
    dir_sign: float
    speed: float
    angle: float
    violator: bool = False
    occluded: bool = False
    turning: bool = False
    turn_t: float = 0.0
    turn_dur: float = 1.35
    turn_pts: tuple[tuple[float, float], tuple[float, float], tuple[float, float]] | None = None
    target_road: str = ""
    target_node: int = 0
    target_lane: int = 0
    target_dir: float = 1.0
    target_pos: float = 0.0
    cooldown_node: int = -1


@dataclass
class Ped:
    pid: int
    node_idx: int
    edge: str          # "N_COR", "S_COR", "W_STR", "E_STR"
    u: float
    dir_sign: float
    speed: float
    waiting: bool = False
    crossing: bool = False


class VideoRecorder:
    def __init__(self, out_path: Path, fps: int = 30) -> None:
        self.out_path = out_path.resolve()
        self.fps = fps
        self._writer = None
        self._np = None
        self._frames = 0

    def open(self) -> bool:
        try:
            import imageio.v2 as imageio
            import numpy as np
        except ImportError as e:
            print(f"[REC ERROR] Missing package: {e}. Run: pip install numpy imageio imageio-ffmpeg")
            return False

        self._np = np
        self.out_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self._writer = imageio.get_writer(
                str(self.out_path),
                fps=self.fps,
                codec="libx264",
                quality=7,
                pixelformat="yuv420p",
            )
            self._frames = 0
            print(f"[REC START] {self.out_path}")
            return True
        except Exception as e:
            print(f"[REC ERROR] Cannot open writer: {e}")
            return False

    def write(self, surface: pygame.Surface) -> None:
        if self._writer is None or self._np is None:
            return
        raw = pygame.image.tobytes(surface, "RGB")
        frame = self._np.frombuffer(raw, dtype=self._np.uint8).reshape((HEIGHT, WIDTH, 3))
        self._writer.append_data(frame)
        self._frames += 1

    def close(self) -> None:
        if self._writer is not None:
            self._writer.close()
            self._writer = None
            print(f"[REC STOP] Saved {self._frames} frames -> {self.out_path}")


def load_violations(run_dir: Path) -> list[dict]:
    path = run_dir / "violations.csv"
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def compute_jam_window(_ev_by_node: dict[str, int]) -> tuple[float, float, list[str]]:
    return CROSS_X[3] - 40.0, CROSS_X[5] + 40.0, ["N5", "N6"]


def signal_state(t: float, node_idx: int, hot_set: set[str]) -> tuple[str, str]:
    nid = NODE_NAMES[node_idx]
    is_hot = nid in hot_set
    period = 32.0 if is_hot else 26.0
    ph = (t + node_idx * 2.4) % period
    main_green = 6.5 if is_hot else 11.0
    if ph < main_green:
        return "GREEN", "RED"
    if ph < main_green + 2.0:
        return "YELLOW", "RED"
    if ph < period - 2.5:
        return "RED", "GREEN"
    return "RED", "YELLOW"


def bezier_eval(
    pts: tuple[tuple[float, float], tuple[float, float], tuple[float, float]],
    u: float,
) -> tuple[float, float, float]:
    p0, p1, p2 = pts
    inv = 1.0 - u
    x = inv * inv * p0[0] + 2.0 * inv * u * p1[0] + u * u * p2[0]
    y = inv * inv * p0[1] + 2.0 * inv * u * p1[1] + u * u * p2[1]
    dx = 2.0 * inv * (p1[0] - p0[0]) + 2.0 * u * (p2[0] - p1[0])
    dy = 2.0 * inv * (p1[1] - p0[1]) + 2.0 * u * (p2[1] - p1[1])
    return x, y, math.atan2(dy, dx)


def veh_xy(v: Veh) -> tuple[float, float]:
    if v.turning and v.turn_pts is not None:
        u = min(1.0, v.turn_t / v.turn_dur)
        x, y, _ = bezier_eval(v.turn_pts, u)
        return x, y
    if v.road == "H":
        return v.pos, MAIN_Y[v.lane]
    cx = CROSS_X[v.node_idx]
    return cx + (-16.0 if v.lane == 0 else 16.0), v.pos


def veh_rect(v: Veh) -> pygame.Rect:
    cfg = KIND_CFG[v.kind]
    x, y = veh_xy(v)
    if v.turning:
        s = max(cfg["len"], cfg["w"])
        return pygame.Rect(int(x - s / 2), int(y - s / 2), int(s), int(s))
    if v.road == "H":
        w, h = cfg["len"], cfg["w"]
    else:
        w, h = cfg["w"], cfg["len"]
    return pygame.Rect(int(x - w / 2), int(y - h / 2), int(w), int(h))


def zebra_rect(node_idx: int, edge: str) -> pygame.Rect:
    cx = CROSS_X[node_idx]
    if edge == "N_COR":
        return pygame.Rect(cx - STREET_W // 2, CORRIDOR_Y - 20, STREET_W, 16)
    if edge == "S_COR":
        return pygame.Rect(cx - STREET_W // 2, CORRIDOR_Y + CORRIDOR_H + 4, STREET_W, 16)
    if edge == "W_STR":
        return pygame.Rect(cx - STREET_W // 2 - 18, CORRIDOR_Y + 4, 16, CORRIDOR_H - 8)
    return pygame.Rect(cx + STREET_W // 2 + 2, CORRIDOR_Y + 4, 16, CORRIDOR_H - 8)


def ped_xy(p: Ped) -> tuple[float, float]:
    zr = zebra_rect(p.node_idx, p.edge)
    if p.edge in ("N_COR", "S_COR"):
        return zr.left + 4 + p.u * (zr.width - 8), zr.centery
    return zr.centerx, zr.top + 4 + p.u * (zr.height - 8)


def box_is_busy(cx: float, vehs: list[Veh], exclude_vid: int, road_to_check: str) -> bool:
    box = pygame.Rect(int(cx - STREET_W / 2 - 2), CORRIDOR_Y - 2, STREET_W + 4, CORRIDOR_H + 4)
    for o in vehs:
        if o.vid == exclude_vid:
            continue
        if (o.road == road_to_check or o.turning) and veh_rect(o).colliderect(box):
            return True
    return False


def lane_slot_free(
    vehs: list[Veh],
    target_lane: int,
    x: float,
    length: float,
    exclude_vid: int,
    pad: float = 20.0,
) -> bool:
    for v in vehs:
        if v.vid == exclude_vid or v.road != "H" or v.lane != target_lane or v.turning:
            continue
        other_len = KIND_CFG[v.kind]["len"]
        if abs(v.pos - x) < 0.5 * (length + other_len) + pad:
            return False
    return True


def v_slot_free(
    vehs: list[Veh],
    node_idx: int,
    target_lane: int,
    y: float,
    length: float,
    exclude_vid: int,
    pad: float = 14.0,
) -> bool:
    for v in vehs:
        if v.vid == exclude_vid or v.road != "V" or v.node_idx != node_idx or v.lane != target_lane or v.turning:
            continue
        other_len = KIND_CFG[v.kind]["len"]
        if abs(v.pos - y) < 0.5 * (length + other_len) + pad:
            return False
    return True


def spawn_vehicles(violations: list[dict], jam_lo: float, jam_hi: float, seed: int = 42) -> list[Veh]:
    rng = random.Random(seed)
    vehs: list[Veh] = []
    vid = 1

    for lane in range(4):
        d = MAIN_DIR[lane]
        x = 70.0
        while x < WIDTH - 70:
            in_jam = (jam_lo - 120.0) <= x <= (jam_hi + 80.0)
            if lane == BUS_LANE_IDX:
                gap = rng.uniform(85.0, 120.0)
                kind, viol = ("CAR", True) if rng.random() < 0.34 else ("B", False)
            else:
                gap = rng.uniform(34.0, 44.0) if in_jam else rng.uniform(56.0, 74.0)
                kind, viol = ("T" if rng.random() < 0.22 else "CAR"), False

            n_idx = min(range(len(CROSS_X)), key=lambda i: abs(CROSS_X[i] - x))
            vehs.append(Veh(vid, kind, "H", n_idx, lane, x, d, 14.0, 0.0 if d > 0 else math.pi, violator=viol))
            vid += 1
            x += gap

    for n_idx in range(len(CROSS_X)):
        for k in range(3):
            vehs.append(Veh(vid, "T" if k == 0 else "CAR", "V", n_idx, 0, 100.0 + k * 62.0, 1.0, 16.0, math.pi / 2))
            vid += 1
        for k in range(3):
            vehs.append(Veh(vid, "T" if k == 2 else "CAR", "V", n_idx, 1, 700.0 - k * 62.0, -1.0, 16.0, -math.pi / 2))
            vid += 1

    occ_nodes = {r.get("node_id") for r in violations if (r.get("occluded_by_bus") or "").lower() in ("true", "1")}
    for v in vehs:
        if v.road == "H" and v.lane == 2 and v.kind == "CAR" and NODE_NAMES[v.node_idx] in occ_nodes and rng.random() < 0.25:
            v.occluded = True
    return vehs


def spawn_peds(seed: int = 42) -> list[Ped]:
    rng = random.Random(seed + 101)
    peds: list[Ped] = []
    pid = 1
    for n_idx in range(len(CROSS_X)):
        for edge in ("N_COR", "S_COR", "W_STR", "E_STR"):
            for k in range(3):
                start_u = 0.0 if k % 2 == 0 else 1.0
                d = 1.0 if start_u == 0.0 else -1.0
                peds.append(Ped(pid, n_idx, edge, start_u, d, rng.uniform(0.09, 0.14), waiting=True, crossing=False))
                pid += 1
    return peds


def zebra_has_vehicle(node_idx: int, edge: str, vehs: list[Veh]) -> bool:
    zr = zebra_rect(node_idx, edge).inflate(4, 4)
    return any(veh_rect(v).colliderect(zr) for v in vehs)


def try_turn_car(
    v: Veh,
    n_idx: int,
    cx: float,
    vehs: list[Veh],
    ped_side: list[bool],
    ped_main: list[bool],
    rng: random.Random,
) -> bool:
    if v.turning or v.cooldown_node == n_idx or v.kind != "CAR":
        return False
    vlen = KIND_CFG[v.kind]["len"]
    if v.road == "H":
        if ped_side[n_idx] or rng.random() >= 0.16:
            return False
        if v.lane in (2, BUS_LANE_IDX):
            go_down = True
        elif v.lane == 0:
            go_down = False
        else:
            return False
        target_lane = 0 if go_down else 1
        target_y = (CORRIDOR_Y + CORRIDOR_H + 34.0) if go_down else (CORRIDOR_Y - 34.0)
        if not v_slot_free(vehs, n_idx, target_lane, target_y, vlen, v.vid, pad=MIN_GAP + 10.0):
            return False
        tx = cx - 16.0 if go_down else cx + 16.0
        p0 = (v.pos, MAIN_Y[v.lane])
        p1 = (tx, MAIN_Y[v.lane])
        p2 = (tx, target_y)
        v.target_road, v.target_node, v.target_lane = "V", n_idx, target_lane
        v.target_dir, v.target_pos = (1.0 if go_down else -1.0), target_y
        v.turning, v.turn_t, v.turn_dur, v.turn_pts, v.cooldown_node = True, 0.0, 1.35, (p0, p1, p2), n_idx
        return True
    else:
        if ped_main[n_idx] or rng.random() >= 0.25:
            return False
        go_right = (v.lane == 1)
        tl = 2 if go_right else 0
        exit_x = cx + (STREET_W / 2.0 + 40.0 if go_right else -(STREET_W / 2.0 + 40.0))
        if not lane_slot_free(vehs, tl, exit_x, vlen, v.vid, pad=MIN_GAP + 14.0):
            return False
        vx = cx + (-16.0 if v.lane == 0 else 16.0)
        p0 = (vx, v.pos)
        p1 = (vx, MAIN_Y[tl])
        p2 = (exit_x, MAIN_Y[tl])
        v.target_road, v.target_node, v.target_lane = "H", n_idx, tl
        v.target_dir, v.target_pos = (1.0 if go_right else -1.0), exit_x
        v.turning, v.turn_t, v.turn_dur, v.turn_pts, v.cooldown_node = True, 0.0, 1.35, (p0, p1, p2), n_idx
        return True


def step_sim(
    vehs: list[Veh],
    peds: list[Ped],
    t: float,
    dt: float,
    rng: random.Random,
    jam_lo: float,
    jam_hi: float,
    hot_set: set[str],
) -> None:
    signals = [signal_state(t, i, hot_set) for i in range(len(CROSS_X))]

    # 1. Pedestrians
    ped_main = [False] * len(CROSS_X)
    ped_side = [False] * len(CROSS_X)
    for p in peds:
        main_s, side_s = signals[p.node_idx]
        light_ok = (side_s == "GREEN") if p.edge in ("W_STR", "E_STR") else (main_s == "GREEN")

        if p.crossing:
            p.u += p.dir_sign * p.speed * dt
            if p.u >= 1.0:
                p.u, p.dir_sign, p.crossing, p.waiting = 1.0, -1.0, False, True
            elif p.u <= 0.0:
                p.u, p.dir_sign, p.crossing, p.waiting = 0.0, 1.0, False, True
        else:
            if light_ok and not zebra_has_vehicle(p.node_idx, p.edge, vehs):
                p.crossing, p.waiting = True, False
                p.u += p.dir_sign * p.speed * dt
            else:
                p.waiting = True

        if p.crossing and 0.02 < p.u < 0.98:
            if p.edge in ("W_STR", "E_STR"):
                ped_main[p.node_idx] = True
            else:
                ped_side[p.node_idx] = True

    # 2. Smooth turns with collision checking at each step of the curve
    for v in vehs:
        if not v.turning or v.turn_pts is None:
            continue
        if (v.turn_t / v.turn_dur) > 0.55:
            if (v.target_road == "V" and ped_side[v.target_node]) or (v.target_road == "H" and ped_main[v.target_node]):
                v.speed = 0.0
                continue

        next_t = min(v.turn_dur, v.turn_t + dt)
        nx, ny, nang = bezier_eval(v.turn_pts, next_t / v.turn_dur)
        cfg = KIND_CFG[v.kind]
        s = max(cfg["len"], cfg["w"])
        next_rect = pygame.Rect(int(nx - s / 2), int(ny - s / 2), int(s), int(s))

        if any(o.vid != v.vid and next_rect.colliderect(veh_rect(o)) for o in vehs):
            v.speed = 0.0
            continue

        if next_t >= v.turn_dur:
            if v.target_road == "H":
                if not lane_slot_free(vehs, v.target_lane, v.target_pos, cfg["len"], v.vid, pad=MIN_GAP + 4.0):
                    v.speed = 0.0
                    continue
            else:
                if not v_slot_free(vehs, v.target_node, v.target_lane, v.target_pos, cfg["len"], v.vid, pad=MIN_GAP + 4.0):
                    v.speed = 0.0
                    continue
            v.turning = False
            v.road, v.node_idx, v.lane = v.target_road, v.target_node, v.target_lane
            v.dir_sign, v.pos, v.speed = v.target_dir, v.target_pos, 16.0
        else:
            v.turn_t = next_t
            v.angle = nang

    # 3. Main Avenue (H)
    for lane in range(4):
        d = MAIN_DIR[lane]
        group = [v for v in vehs if v.road == "H" and v.lane == lane and not v.turning]
        group.sort(key=lambda v: v.pos, reverse=(d > 0))

        for i, v in enumerate(group):
            cfg = KIND_CFG[v.kind]
            target_v = cfg["vmax"] * (0.95 if lane == BUS_LANE_IDX else 1.0)
            if lane != BUS_LANE_IDX and jam_lo <= v.pos <= jam_hi:
                target_v *= 0.14

            if lane == 2 and v.kind == "CAR" and jam_lo <= v.pos <= jam_hi and v.speed < 14.0:
                if rng.random() < 0.025 and lane_slot_free(vehs, BUS_LANE_IDX, v.pos, cfg["len"], v.vid, pad=20.0):
                    v.lane, v.violator = BUS_LANE_IDX, True
                    continue
            if lane == BUS_LANE_IDX and v.violator and v.pos > jam_hi + 30.0:
                if rng.random() < 0.015 and lane_slot_free(vehs, 2, v.pos, cfg["len"], v.vid, pad=20.0):
                    v.lane = 2
                    continue

            desired_v = target_v
            if i > 0:
                ahead = group[i - 1]
                gap = (ahead.pos - v.pos) * d - 0.5 * (cfg["len"] + KIND_CFG[ahead.kind]["len"])
                if gap <= 8.0:
                    desired_v = 0.0
                elif gap < 56.0:
                    desired_v = min(desired_v, target_v * ((gap - 8.0) / (56.0 - 8.0)))

            in_box = any(abs(v.pos - cx) < STREET_W / 2.0 + 4.0 for cx in CROSS_X)
            turned_this_step = False
            for n_idx, cx in enumerate(CROSS_X):
                main_s, _ = signals[n_idx]
                stop_x = cx - d * (STREET_W / 2.0 + 24.0)
                dist_stop = (stop_x - v.pos) * d
                v_busy = box_is_busy(cx, vehs, v.vid, "V")
                if 0.0 < dist_stop < 52.0 and (main_s != "GREEN" or ped_main[n_idx] or v_busy):
                    desired_v = min(desired_v, 0.0 if dist_stop < 12.0 else target_v * 0.25)
                if abs(v.pos - cx) < 14.0 and main_s == "GREEN" and not ped_main[n_idx]:
                    if try_turn_car(v, n_idx, cx, vehs, ped_side, ped_main, rng):
                        turned_this_step = True
                        break
            if turned_this_step:
                continue

            dv = desired_v - v.speed
            step_dv = cfg["accel"] * dt * (2.6 if dv < 0 else 1.0)
            v.speed = max(0.0, v.speed + max(-step_dv, min(step_dv, dv)))
            next_pos = v.pos + d * v.speed * dt

            if i > 0:
                ahead = group[i - 1]
                min_dist = 0.5 * (cfg["len"] + KIND_CFG[ahead.kind]["len"]) + MIN_GAP
                if (ahead.pos - next_pos) * d < min_dist:
                    next_pos, v.speed = ahead.pos - d * min_dist, 0.0

            tr = pygame.Rect(
                int(next_pos - cfg["len"] / 2),
                int(MAIN_Y[v.lane] - cfg["w"] / 2),
                int(cfg["len"]),
                int(cfg["w"]),
            )
            blocked_by_ped = (not in_box) and any(
                ped_main[ni] and (tr.colliderect(zebra_rect(ni, "W_STR")) or tr.colliderect(zebra_rect(ni, "E_STR")))
                for ni in range(len(CROSS_X))
            )
            other_v = [veh_rect(o) for o in vehs if o.vid != v.vid and (o.road == "V" or o.turning)]
            if blocked_by_ped or ((not in_box) and any(tr.colliderect(r) for r in other_v)):
                v.speed = 0.0
            else:
                v.pos = next_pos

            v.angle = 0.0 if d > 0 else math.pi

        for v in group:
            if d > 0 and v.pos > WIDTH - 38:
                tail = min((o.pos for o in group if o.vid != v.vid), default=WIDTH)
                if tail > 95.0:
                    v.pos, v.speed, v.cooldown_node = 58.0, 14.0, -1
            elif d < 0 and v.pos < 38:
                tail = max((o.pos for o in group if o.vid != v.vid), default=0.0)
                if tail < WIDTH - 95.0:
                    v.pos, v.speed, v.cooldown_node = WIDTH - 58.0, 14.0, -1

    # 4. Small Streets (V)
    for n_idx, cx in enumerate(CROSS_X):
        _, side_s = signals[n_idx]
        for lane, d in ((0, 1.0), (1, -1.0)):
            group = [v for v in vehs if v.road == "V" and v.node_idx == n_idx and v.lane == lane and not v.turning]
            group.sort(key=lambda v: v.pos, reverse=(d > 0))
            for i, v in enumerate(group):
                cfg = KIND_CFG[v.kind]
                target_v = cfg["vmax"] * 0.65
                desired_v = target_v
                if i > 0:
                    ahead = group[i - 1]
                    gap = (ahead.pos - v.pos) * d - 0.5 * (cfg["len"] + KIND_CFG[ahead.kind]["len"])
                    if gap <= 8.0:
                        desired_v = 0.0
                    elif gap < 52.0:
                        desired_v = min(desired_v, target_v * ((gap - 8.0) / (52.0 - 8.0)))

                in_box = (CORRIDOR_Y - 4.0) <= v.pos <= (CORRIDOR_Y + CORRIDOR_H + 4.0)
                stop_y = (CORRIDOR_Y - 26.0) if d > 0 else (CORRIDOR_Y + CORRIDOR_H + 26.0)
                dist_stop = (stop_y - v.pos) * d
                h_busy = box_is_busy(cx, vehs, v.vid, "H")
                if 0.0 < dist_stop < 50.0 and (side_s != "GREEN" or ped_side[n_idx] or h_busy):
                    desired_v = min(desired_v, 0.0 if dist_stop < 12.0 else target_v * 0.25)

                if abs(v.pos - stop_y) < 16.0 and side_s == "GREEN" and not ped_side[n_idx] and not h_busy:
                    if try_turn_car(v, n_idx, cx, vehs, ped_side, ped_main, rng):
                        continue

                dv = desired_v - v.speed
                step_dv = cfg["accel"] * dt * (2.6 if dv < 0 else 1.0)
                v.speed = max(0.0, v.speed + max(-step_dv, min(step_dv, dv)))
                next_pos = v.pos + d * v.speed * dt

                if i > 0:
                    ahead = group[i - 1]
                    min_dist = 0.5 * (cfg["len"] + KIND_CFG[ahead.kind]["len"]) + MIN_GAP
                    if (ahead.pos - next_pos) * d < min_dist:
                        next_pos, v.speed = ahead.pos - d * min_dist, 0.0

                vx = cx + (-16.0 if v.lane == 0 else 16.0)
                tr = pygame.Rect(
                    int(vx - cfg["w"] / 2),
                    int(next_pos - cfg["len"] / 2),
                    int(cfg["w"]),
                    int(cfg["len"]),
                )
                blocked_by_ped = (not in_box) and ped_side[n_idx] and (
                    tr.colliderect(zebra_rect(n_idx, "N_COR")) or tr.colliderect(zebra_rect(n_idx, "S_COR"))
                )
                other_h = [veh_rect(o) for o in vehs if o.vid != v.vid and (o.road == "H" or o.turning)]
                if blocked_by_ped or ((not in_box) and any(tr.colliderect(r) for r in other_h)):
                    v.speed = 0.0
                else:
                    v.pos = next_pos

                v.angle = math.pi / 2 if d > 0 else -math.pi / 2

            for v in group:
                if d > 0 and v.pos > 736:
                    tail = min((o.pos for o in group if o.vid != v.vid), default=736.0)
                    if tail > 150.0:
                        v.pos, v.speed, v.cooldown_node = 88.0, 14.0, -1
                elif d < 0 and v.pos < 82:
                    tail = max((o.pos for o in group if o.vid != v.vid), default=82.0)
                    if tail < 670.0:
                        v.pos, v.speed, v.cooldown_node = 730.0, 14.0, -1


def draw_rotated_box(
    screen: pygame.Surface,
    cx: float,
    cy: float,
    length: float,
    width: float,
    angle: float,
    color: tuple[int, int, int],
    outline: tuple[int, int, int] = (14, 17, 22),
    outline_w: int = 1,
    tag: str | None = None,
    font: pygame.font.Font | None = None,
) -> None:
    hw, hh = length / 2.0, width / 2.0
    ca, sa = math.cos(angle), math.sin(angle)
    pts = [(cx + x * ca - y * sa, cy + x * sa + y * ca) for x, y in [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]]
    pygame.draw.polygon(screen, color, pts)
    pygame.draw.polygon(screen, outline, pts, outline_w)
    if tag and font:
        g = font.render(tag, True, (14, 17, 22))
        screen.blit(g, (int(cx - g.get_width() / 2), int(cy - g.get_height() / 2)))


def run_sketch_replay(run_dir: Path, _seg_lengths=None, record_path: Path | None = None) -> None:
    violations = load_violations(run_dir)
    ev_by_node = defaultdict(int)
    occ_by_node = defaultdict(int)
    for r in violations:
        nid = r.get("node_id", "")
        ev_by_node[nid] += 1
        if (r.get("occluded_by_bus") or "").lower() in ("true", "1"):
            occ_by_node[nid] += 1

    jam_lo, jam_hi, hot_nodes = compute_jam_window(ev_by_node)
    hot_set = set(hot_nodes)

    rng = random.Random(42)
    vehs = spawn_vehicles(violations, jam_lo, jam_hi, seed=42)
    peds = spawn_peds(seed=42)

    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption(f"QADALYS Urban Jam — {run_dir.name}")
    clock = pygame.time.Clock()
    font = pygame.font.SysFont("Menlo", 13, bold=True)
    small = pygame.font.SysFont("Menlo", 11)
    tiny = pygame.font.SysFont("Menlo", 9, bold=True)

    recorder = None
    if record_path is not None:
        rec = VideoRecorder(record_path, fps=30)
        if rec.open():
            recorder = rec

    paused = False
    speed_mult = 1.0
    sim_t = 0.0
    running = True

    try:
        while running:
            raw_dt = clock.tick(FPS) / 1000.0
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    running = False
                elif ev.type == pygame.KEYDOWN:
                    if ev.key in (pygame.K_ESCAPE, pygame.K_q):
                        running = False
                    elif ev.key == pygame.K_SPACE:
                        paused = not paused
                    elif ev.key == pygame.K_1:
                        speed_mult = 1.0
                    elif ev.key == pygame.K_2:
                        speed_mult = 2.0
                    elif ev.key == pygame.K_3:
                        speed_mult = 3.0
                    elif ev.key == pygame.K_r:
                        if recorder is None:
                            rec = VideoRecorder(run_dir / "sketch_replay.mp4", fps=30)
                            if rec.open():
                                recorder = rec
                        else:
                            recorder.close()
                            recorder = None

            if not paused:
                dt = min(raw_dt, 0.05) * speed_mult
                sim_t += dt
                step_sim(vehs, peds, sim_t, dt, rng, jam_lo, jam_hi, hot_set)

            screen.fill(BG)
            for x in range(0, WIDTH, 24):
                pygame.draw.line(screen, GRID, (x, 0), (x, HEIGHT), 1)
            for y in range(0, HEIGHT, 24):
                pygame.draw.line(screen, GRID, (0, y), (WIDTH, y), 1)

            rec_tag = " | REC" if recorder is not None else ""
            hot_label = "-".join(hot_nodes)
            screen.blit(
                font.render(f"{run_dir.name} | t={sim_t:5.1f}s | {speed_mult:.0f}x | jam:{hot_label}{rec_tag}", True, TEXT),
                (36, 14),
            )
            screen.blit(small.render("[SPACE] Pause  [1/2/3] Speed  [R] Record MP4  [Q] Quit", True, MUTED), (36, 34))

            bounds = [40] + CROSS_X + [WIDTH - 40]
            for i in range(len(bounds) - 1):
                x0 = bounds[i] + STREET_W // 2 + 16
                x1 = bounds[i + 1] - STREET_W // 2 - 16
                if x1 - x0 > 12:
                    pygame.draw.rect(screen, BLOCK, (x0, 76, x1 - x0, CORRIDOR_Y - 98), border_radius=4)
                    pygame.draw.rect(
                        screen,
                        BLOCK,
                        (x0, CORRIDOR_Y + CORRIDOR_H + 22, x1 - x0, 718 - (CORRIDOR_Y + CORRIDOR_H + 22)),
                        border_radius=4,
                    )

            for cx in CROSS_X:
                pygame.draw.rect(screen, ROAD, (cx - STREET_W // 2, 76, STREET_W, 664))
                pygame.draw.line(screen, MARK, (cx, 76), (cx, CORRIDOR_Y - 20), 1)
                pygame.draw.line(screen, MARK, (cx, CORRIDOR_Y + CORRIDOR_H + 20), (cx, 740), 1)

            pygame.draw.rect(screen, ROAD, (40, CORRIDOR_Y, WIDTH - 80, CORRIDOR_H))
            pygame.draw.rect(screen, BUS_LANE, (40, MAIN_Y[BUS_LANE_IDX] - 15, WIDTH - 80, 30))
            pygame.draw.rect(screen, MEDIAN, (40, CORRIDOR_Y + CORRIDOR_H // 2 - 5, WIDTH - 80, 10))
            for y in (CORRIDOR_Y + 37, CORRIDOR_Y + CORRIDOR_H - 37):
                pygame.draw.line(screen, MARK, (40, y), (WIDTH - 40, y), 1)
            screen.blit(tiny.render("A", True, (250, 204, 21)), (48, MAIN_Y[BUS_LANE_IDX] - 6))

            c_map = {"GREEN": (34, 197, 94), "YELLOW": (234, 179, 8), "RED": (239, 68, 68)}
            for idx, (nid, cx) in enumerate(zip(NODE_NAMES, CROSS_X)):
                for edge in ("N_COR", "S_COR"):
                    zr = zebra_rect(idx, edge)
                    pygame.draw.rect(screen, CROSS_BG, zr)
                    for sx in range(zr.left + 4, zr.right - 4, 10):
                        pygame.draw.rect(screen, ZEBRA, (sx, zr.top + 2, 5, zr.height - 4))

                for edge in ("W_STR", "E_STR"):
                    zr = zebra_rect(idx, edge)
                    pygame.draw.rect(screen, CROSS_BG, zr)
                    for sy in range(zr.top + 4, zr.bottom - 4, 10):
                        pygame.draw.rect(screen, ZEBRA, (zr.left + 2, sy, zr.width - 4, 5))

                main_s, side_s = signal_state(sim_t, idx, hot_set)
                pygame.draw.circle(screen, c_map[main_s], (cx - STREET_W // 2 - 10, CORRIDOR_Y - 26), 6)
                pygame.draw.circle(screen, c_map[side_s], (cx + STREET_W // 2 + 10, CORRIDOR_Y - 26), 6)

                lbl_col = (249, 115, 22) if nid in hot_set else TEXT
                screen.blit(font.render(nid, True, lbl_col), (cx - 12, 54))
                screen.blit(small.render(f"e:{ev_by_node[nid]} o:{occ_by_node[nid]}", True, lbl_col), (cx - 36, 748))

            pygame.draw.rect(
                screen,
                (249, 115, 22),
                pygame.Rect(int(jam_lo), CORRIDOR_Y + 2, int(max(40.0, jam_hi - jam_lo)), CORRIDOR_H - 4),
                1,
                border_radius=3,
            )

            for v in vehs:
                cfg = KIND_CFG[v.kind]
                col = (249, 115, 22) if v.occluded else cfg["color"]
                x, y = veh_xy(v)
                tag = v.kind if v.kind in ("B", "T") else None
                draw_rotated_box(screen, x, y, cfg["len"], cfg["w"], v.angle, col, outline=(14, 17, 22), outline_w=1, tag=tag, font=tiny)

            for p in peds:
                x, y = ped_xy(p)
                pygame.draw.circle(screen, PED_WAIT if p.waiting else PED_WALK, (int(x), int(y)), 4)
                pygame.draw.circle(screen, (14, 17, 22), (int(x), int(y)), 4, 1)

            leg = pygame.Rect(36, 782, WIDTH - 72, 114)
            pygame.draw.rect(screen, (16, 18, 23), leg, border_radius=6)
            pygame.draw.rect(screen, (72, 80, 96), leg, 1, border_radius=6)
            screen.blit(
                font.render(f"B=BUS (A-lane)  T=TRUCK  CAR=CAR  |  Jam: {hot_label}", True, TEXT),
                (56, 804),
            )
            screen.blit(
                small.render(f"Violations: {len(violations)}  |  Anti-gridlock + per-step turn collision + yield to peds", True, MUTED),
                (56, 842),
            )

            pygame.display.flip()
            if recorder is not None:
                recorder.write(screen)
    finally:
        if recorder is not None:
            recorder.close()
        pygame.quit()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("run_dir", nargs="?", default="data/outputs/clear_peak_seed_42")
    parser.add_argument("--record", type=Path, default=None, help="Save MP4 via imageio-ffmpeg")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    run_path = Path(args.run_dir)
    if not run_path.is_absolute() and not run_path.exists():
        run_path = root / run_path
    run_sketch_replay(run_path, record_path=args.record)


if __name__ == "__main__":
    main()
