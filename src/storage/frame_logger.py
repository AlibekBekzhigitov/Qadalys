from pathlib import Path
from typing import Iterable


class FrameCsvLogger:
    HEADER = "t,node_id,signal,veh_id,veh_class,lane_idx,offset_m,occluded\n"

    def __init__(self, out_path: Path, stride_s: float = 1.0) -> None:
        self.out_path = out_path
        self.stride_s = stride_s
        self._next_t = 0.0
        self._fh = None

    def open(self) -> None:
        self.out_path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = self.out_path.open("w", encoding="utf-8")
        self._fh.write(self.HEADER)

    def write_if_due(
        self,
        t: float,
        segments: Iterable,
        vehicles: Iterable,
        signals: dict[str, str],
    ) -> None:
        if self._fh is None or t + 1e-9 < self._next_t:
            return
        seg_list = list(segments)
        for v in vehicles:
            if v.exit_time_s is not None:
                continue
            if not (0 <= v.seg_idx < len(seg_list)):
                continue
            seg = seg_list[v.seg_idx]
            node_id = seg.node_id
            sig = signals.get(node_id, "UNKNOWN")
            vc = v.veh_class.value if hasattr(v.veh_class, "value") else str(v.veh_class)
            occ = int(bool(getattr(v, "last_occluded", False)))
            self._fh.write(
                f"{t:.1f},{node_id},{sig},{v.veh_id},{vc},{v.lane_idx},{v.offset_m:.1f},{occ}\n"
            )
        self._next_t = t + self.stride_s

    def close(self) -> None:
        if self._fh is not None:
            self._fh.close()
            self._fh = None
