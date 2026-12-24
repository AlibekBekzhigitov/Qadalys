import csv
from collections import defaultdict
from pathlib import Path
import pygame

LANE_Y = {0: 155, 1: 192, 2: 229}
CLASS_LEN = {"bus": 48, "car": 22, "moto": 12, "emergency": 26}
CLASS_COLOR = {
    "bus": (229, 169, 60),
    "car": (110, 168, 254),
    "moto": (155, 229, 100),
    "emergency": (255, 107, 107),
}
SIG_COLOR = {
    "GREEN": (72, 185, 120),
    "YELLOW": (229, 169, 60),
    "RED": (225, 75, 75),
}


def load_frames(path: Path) -> tuple[list[float], dict[float, list[dict]]]:
    by_t = defaultdict(list)
    with path.open("r", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            by_t[float(r["t"])].append(r)
    times = sorted(by_t)
    return times, by_t


def run_pygame_replay(csv_path: Path, seg_lengths: dict[str, float]) -> None:
    times, by_t = load_frames(csv_path)
    pygame.init()
    w, h = 1240, 360
    screen = pygame.display.set_mode((w, h))
    pygame.display.set_caption(f"qadalys replay — {csv_path.parent.name}")
    clock = pygame.time.Clock()
    font = pygame.font.SysFont("Menlo", 14)
    big = pygame.font.SysFont("Menlo", 18, bold=True)

    idx = 0
    playing = True
    speed = 1

    while True:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                return
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_ESCAPE, pygame.K_q):
                    pygame.quit()
                    return
                if event.key == pygame.K_SPACE:
                    playing = not playing
                if event.key == pygame.K_RIGHT and times:
                    playing = False
                    idx = min(len(times) - 1, idx + 1)
                if event.key == pygame.K_LEFT and times:
                    playing = False
                    idx = max(0, idx - 1)
                if event.key in (pygame.K_1, pygame.K_2, pygame.K_4):
                    speed = int(event.unicode)

        screen.fill((18, 20, 24))

        if times:
            t = times[idx]
            rows = by_t[t]
            status = "PLAY" if playing else "PAUSE"
            screen.blit(
                big.render(
                    f"{csv_path.parent.name}  t={t:.1f}s  [{idx + 1}/{len(times)}]  {status}  x{speed}",
                    True,
                    (230, 234, 240),
                ),
                (28, 24),
            )
            screen.blit(
                font.render("Space: play/pause | Left/Right: step | 1/2/4: speed | Q: quit", True, (140, 148, 162)),
                (28, 52),
            )

            # Полотно коридора (3 полосы)
            pygame.draw.rect(screen, (36, 40, 48), (28, 132, 1184, 118), border_radius=6)
            for ln in (173, 211):
                pygame.draw.line(screen, (72, 78, 90), (28, ln), (1212, ln), 1)

            total_len = sum(seg_lengths.values()) or 1.0
            node_boxes = {}
            x_cur = 28.0
            for nid, length in seg_lengths.items():
                seg_w = (length / total_len) * 1184.0
                node_boxes[nid] = (x_cur, x_cur + seg_w, length)
                pygame.draw.line(screen, (96, 104, 120), (x_cur + seg_w, 112), (x_cur + seg_w, 266), 1)
                screen.blit(font.render(nid, True, (165, 173, 186)), (x_cur + 6, 94))
                x_cur += seg_w

            signals = {}
            for r in rows:
                nid = r["node_id"]
                if nid not in node_boxes:
                    continue
                x0, x1, length = node_boxes[nid]
                off = max(0.0, min(float(r["offset_m"]), length))
                px = x0 + (off / length) * (x1 - x0)
                lane = int(r["lane_idx"])
                py = LANE_Y.get(lane, 192)
                vc = r["veh_class"]
                clen = CLASS_LEN.get(vc, 20)
                color = (225, 75, 75) if r["occluded"] == "1" else CLASS_COLOR.get(vc, (210, 214, 220))
                rect = pygame.Rect(int(px - clen), py - 10, clen, 20)
                pygame.draw.rect(screen, color, rect, border_radius=3)
                if "signal" in r and r["signal"]:
                    signals[nid] = r["signal"]

            for nid, sig in signals.items():
                _, x1, _ = node_boxes[nid]
                pygame.draw.circle(screen, SIG_COLOR.get(sig, (90, 96, 110)), (int(x1), 284), 7)

            if playing:
                if idx + speed < len(times):
                    idx += speed
                else:
                    idx = len(times) - 1
                    playing = False

        pygame.display.flip()
        clock.tick(15)
