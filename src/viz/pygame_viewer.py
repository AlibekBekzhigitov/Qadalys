import csv
from collections import defaultdict
from pathlib import Path
import pygame

COLORS = {
    "bg": (18, 20, 24),
    "road": (36, 40, 48),
    "lane": (90, 96, 110),
    "hot": (210, 120, 40),
    "text": (230, 234, 240),
    "muted": (140, 148, 162),
    "ok": (72, 185, 120),
    "occ": (225, 75, 75),
}


def load_nodes(run_dir: Path) -> list[dict]:
    path = run_dir.parent / "by_node_metrics.csv"
    rows = []
    if path.exists():
        with path.open("r", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["run"] == run_dir.name:
                    rows.append(r)
    if rows:
        return sorted(rows, key=lambda x: x["node_id"])

    by_node = defaultdict(lambda: {"total": 0, "detected": 0, "occluded": 0})
    with (run_dir / "violations.csv").open("r", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            st = by_node[r["node_id"]]
            st["total"] += 1
            st["detected"] += int(r["detected_by_camera"] == "True")
            st["occluded"] += int(r["occluded_by_bus"] == "True")
    return [
        {"node_id": k, "total": v["total"], "detected": v["detected"], "occluded": v["occluded"]}
        for k, v in sorted(by_node.items())
    ]


def run_viewer(run_dirs: list[Path]) -> None:
    pygame.init()
    w, h = 1160, 520
    screen = pygame.display.set_mode((w, h))
    pygame.display.set_caption("qadalys — corridor viewer")
    clock = pygame.time.Clock()
    font = pygame.font.SysFont("Menlo", 15)
    big = pygame.font.SysFont("Menlo", 20, bold=True)

    idx = 0
    selected_node = None

    while True:
        run_dir = run_dirs[idx]
        nodes = load_nodes(run_dir)
        max_total = max((int(n["total"]) for n in nodes), default=1)
        max_occ = max((int(n["occluded"]) for n in nodes), default=1)

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                return
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_ESCAPE, pygame.K_q):
                    pygame.quit()
                    return
                if event.key in (pygame.K_RIGHT, pygame.K_d):
                    idx = (idx + 1) % len(run_dirs)
                    selected_node = None
                if event.key in (pygame.K_LEFT, pygame.K_a):
                    idx = (idx - 1) % len(run_dirs)
                    selected_node = None
                if pygame.K_1 <= event.key <= pygame.K_9:
                    k = event.key - pygame.K_1
                    if k < len(run_dirs):
                        idx = k
                        selected_node = None
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                mx, my = event.pos
                selected_node = None
                for i, n in enumerate(nodes):
                    x = 70 + i * 150
                    if pygame.Rect(x, 150, 125, 170).collidepoint(mx, my):
                        selected_node = n

        screen.fill(COLORS["bg"])
        screen.blit(big.render(f"{run_dir.name}  [{idx + 1}/{len(run_dirs)}]", True, COLORS["text"]), (70, 32))
        screen.blit(font.render("Keys: Left/Right or 1..3 switch seed | Click node | Q quit", True, COLORS["muted"]), (70, 62))

        # Corridor strip (3 lanes)
        pygame.draw.rect(screen, COLORS["road"], (70, 105, 1020, 78), border_radius=6)
        for lane in range(1, 3):
            y = 105 + lane * 26
            pygame.draw.line(screen, COLORS["lane"], (70, y), (1090, y), 1)

        # Nodes N1..N7
        for i, n in enumerate(nodes):
            x = 70 + i * 150
            total = int(n["total"])
            occ = int(n["occluded"])
            is_hot = n["node_id"] in {"N5", "N6"}
            rect = pygame.Rect(x, 205, 125, 145)
            border = COLORS["hot"] if is_hot else COLORS["lane"]
            pygame.draw.rect(screen, (28, 32, 40), rect, border_radius=6)
            pygame.draw.rect(screen, border, rect, width=2, border_radius=6)

            # Volume bar
            vh = int((total / max_total) * 75)
            pygame.draw.rect(screen, COLORS["ok"], (x + 16, 335 - vh, 36, vh), border_radius=3)

            # Occlusion bar
            oh = int((occ / max_occ) * 75) if max_occ else 0
            pygame.draw.rect(screen, COLORS["occ"], (x + 68, 335 - oh, 36, oh), border_radius=3)

            screen.blit(big.render(n["node_id"], True, COLORS["text"]), (x + 12, 214))
            screen.blit(font.render(f"ev:{total}", True, COLORS["text"]), (x + 12, 242))
            screen.blit(font.render(f"occ:{occ}", True, COLORS["occ"]), (x + 68, 242))

        if selected_node:
            info = (
                f"{selected_node['node_id']}: total={selected_node['total']}  "
                f"detected={selected_node['detected']}  occluded={selected_node['occluded']}"
            )
            screen.blit(font.render(info, True, COLORS["hot"]), (70, 390))

        pygame.display.flip()
        clock.tick(30)
