import csv
import math
import os
import sys
from collections import defaultdict
from pathlib import Path
import pygame

try:
    import numpy as np
    import imageio.v2 as imageio
    HAS_VIDEO = True
except ImportError:
    HAS_VIDEO = False

WIDTH, HEIGHT = 1440, 820
FPS = 60

BG = (24, 26, 32)
PANEL = (18, 20, 26)
ROAD = (38, 42, 50)
HOT_ROAD = (56, 44, 36)
LANE_LINE = (85, 94, 110)
BORDER = (120, 130, 150)
HOT_BORDER = (249, 115, 22)
TEXT = (235, 238, 245)
MUTED = (150, 158, 175)

CLASS_COLOR = {
    "bus": (234, 179, 8),
    "car": (59, 130, 246),
    "moto": (34, 197, 94),
    "emergency": (239, 68, 68),
}
CLASS_LEN = {"bus": 44, "car": 20, "moto": 12, "emergency": 24}


def load_frames_csv(path: Path):
    by_t = defaultdict(list)
    nodes_order = []
    seen = set()
    with path.open("r", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            t = float(r["t"])
            by_t[t].append(r)
            nid = r["node_id"]
            if nid not in seen:
                seen.add(nid)
                nodes_order.append(nid)
    return sorted(by_t), by_t, sorted(nodes_order)


def load_violations_log(run_dir: Path):
    path = run_dir / "violations.csv"
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def run_qadalys_replay(run_dir: Path, seg_lengths: dict[str, float] | None = None):
    frames_path = run_dir / "frames.csv"
    has_frames = frames_path.exists()
    violations = load_violations_log(run_dir)

    if has_frames:
        times, by_t, nodes = load_frames_csv(frames_path)
    else:
        nodes = sorted({r["node_id"] for r in violations}) or ["N1", "N2", "N3", "N4", "N5", "N6", "N7"]
        times, by_t = [], {}

    if not seg_lengths:
        seg_lengths = {n: 400.0 for n in nodes}
    total_len = sum(seg_lengths.get(n, 400.0) for n in nodes) or 1.0

    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption(f"QADALYS Replay — {run_dir.name}")
    clock = pygame.time.Clock()

    font = pygame.font.SysFont("Menlo", 14, bold=True)
    small = pygame.font.SysFont("Menlo", 12)
    title = pygame.font.SysFont("Menlo", 18, bold=True)

    idx = 0
    speed = 1
    paused = False
    recording = False
    writer = None
    out_mp4 = os.path.abspath(run_dir / "qadalys_replay.mp4")

    # Предрасчёт событий по узлам для бокового лога
    occ_by_node = defaultdict(int)
    ev_by_node = defaultdict(int)
    for r in violations:
        nid = r["node_id"]
        ev_by_node[nid] += 1
        if (r.get("occluded_by_bus") or "").lower() == "true":
            occ_by_node[nid] += 1

    running = True
    while running:
        clock.tick(FPS)
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                running = False
            elif ev.type == pygame.KEYDOWN:
                if ev.key in (pygame.K_ESCAPE, pygame.K_q):
                    running = False
                elif ev.key == pygame.K_SPACE:
                    paused = not paused
                elif ev.key == pygame.K_1:
                    speed = 1
                elif ev.key == pygame.K_2:
                    speed = 4
                elif ev.key == pygame.K_3:
                    speed = 12
                elif ev.key == pygame.K_RIGHT and times:
                    paused = False
                    idx = min(len(times) - 1, idx + 1)
                elif ev.key == pygame.K_LEFT and times:
                    paused = False
                    idx = max(0, idx - 1)
                elif ev.key == pygame.K_g and HAS_VIDEO:
                    if not recording:
                        writer = imageio.get_writer(out_mp4, fps=30, codec="libx264", quality=7, pixelformat="yuv420p")
                        recording = True
                    else:
                        recording = False
                        writer.close()
                        writer = None

        screen.fill(BG)
        t_label = f"t={times[idx]:.1f}s [{idx+1}/{len(times)}]" if times else "NO frames.csv (static nodes)"
        rec_tag = "  ● REC MP4" if recording else ""
        screen.blit(title.render(f"QADALYS — {run_dir.name} | {t_label} | {speed}x{rec_tag}", True, TEXT), (40, 18))
        screen.blit(small.render("[SPACE] Pause | [1/2/3] Speed | [LEFT/RIGHT] Step | [G] MP4 | [Q] Quit", True, MUTED), (40, 48))

        # Коридор (левая часть) + журнал событий (правая часть)
        corridor_rect = pygame.Rect(40, 90, 1020, 560)
        log_rect = pygame.Rect(1080, 90, 320, 560)
        pygame.draw.rect(screen, PANEL, corridor_rect, border_radius=8)
        pygame.draw.rect(screen, BORDER, corridor_rect, 2, border_radius=8)
        pygame.draw.rect(screen, PANEL, log_rect, border_radius=8)
        pygame.draw.rect(screen, BORDER, log_rect, 2, border_radius=8)

        # Сегменты коридора
        y_cur = 115.0
        usable_h = 510.0
        node_boxes = {}
        for nid in nodes:
            seg_h = max(48.0, (seg_lengths.get(nid, 400.0) / total_len) * usable_h)
            rect = pygame.Rect(70, int(y_cur), 960, int(seg_h) - 6)
            is_hot = nid in {"N5", "N6"}
            pygame.draw.rect(screen, HOT_ROAD if is_hot else ROAD, rect, border_radius=5)
            pygame.draw.rect(screen, HOT_BORDER if is_hot else BORDER, rect, 2 if is_hot else 1, border_radius=5)

            # 3 полосы (0, 1, 2 = A-полоса)
            for ln in (1, 2):
                ly = rect.top + int(rect.height * ln / 3)
                pygame.draw.line(screen, LANE_LINE, (rect.left + 6, ly), (rect.right - 6, ly), 1)

            # Конус камеры у узла
            cone = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            cx, cy = rect.right - 18, rect.top + 12
            pts = [(cx, cy), (cx - 95, cy - 28), (cx - 95, cy + 28)]
            pygame.draw.polygon(cone, (239, 68, 68, 45), pts)
            screen.blit(cone, (0, 0))

            lbl = f"{nid}  ev:{ev_by_node[nid]}  occ:{occ_by_node[nid]}"
            screen.blit(small.render(lbl, True, HOT_BORDER if is_hot else TEXT), (rect.left + 10, rect.top + 4))
            node_boxes[nid] = rect
            y_cur += seg_h

        # Отрисовка ТС из frames.csv
        if times:
            rows = by_t[times[idx]]
            for r in rows:
                nid = r["node_id"]
                rect = node_boxes.get(nid)
                if not rect:
                    continue
                length = seg_lengths.get(nid, 400.0) or 1.0
                off = max(0.0, min(float(r["offset_m"]), length))
                px = rect.left + 12 + (off / length) * max(1.0, rect.width - 64)
                lane = max(0, min(2, int(r["lane_idx"])))
                py = rect.top + int((lane + 0.5) * rect.height / 3)
                vc = r.get("veh_class", "car")
                clen = CLASS_LEN.get(vc, 20)
                occ = r.get("occluded") == "1"
                col = (225, 75, 75) if occ else CLASS_COLOR.get(vc, (147, 197, 253))
                pygame.draw.rect(screen, col, pygame.Rect(int(px - clen), py - 6, clen, 12), border_radius=2)
                if occ:
                    pygame.draw.rect(screen, (255, 255, 255), pygame.Rect(int(px - clen), py - 6, clen, 12), 1, border_radius=2)

            if not paused:
                if idx + speed < len(times):
                    idx += speed
                else:
                    idx = len(times) - 1
                    paused = True

        # Правая колонка: последние нарушения
        screen.blit(font.render("VIOLATIONS LOG", True, TEXT), (1096, 106))
        tail = violations[-28:] if violations else []
        for i, r in enumerate(tail):
            line = f"{r.get('node_id','?')} {r.get('veh_id','?')} occ={r.get('occluded_by_bus','?')}"
            screen.blit(small.render(line[:38], True, MUTED), (1096, 134 + i * 17))

        # Нижняя панель
        foot = pygame.Rect(40, 675, 1360, 110)
        pygame.draw.rect(screen, PANEL, foot, border_radius=8)
        pygame.draw.rect(screen, BORDER, foot, 1, border_radius=8)
        screen.blit(font.render(f"Events: {len(violations)} | Hot nodes: N5, N6 | Video out: {out_mp4}", True, TEXT), (58, 695))

        if recording and writer is not None:
            raw = pygame.image.tostring(screen, "RGB")
            arr = np.frombuffer(raw, dtype=np.uint8).reshape((HEIGHT, WIDTH, 3))
            writer.append_data(arr)

        pygame.display.flip()

    if writer is not None:
        writer.close()
    pygame.quit()
    sys.exit()
