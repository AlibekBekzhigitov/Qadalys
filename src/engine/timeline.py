from domain.codes import Phase


def get_phase(t_s: float, tl: dict) -> Phase:
    if t_s < tl["warmup_end_s"]:
        return Phase.WARMUP
    if t_s < tl["pre_peak_end_s"]:
        return Phase.PRE_PEAK
    if t_s < tl["peak_end_s"]:
        return Phase.PEAK
    return Phase.COOLDOWN


def format_clock_1730(t_s: float) -> str:
    total_sec = int(17 * 3600 + 30 * 60 + t_s)
    hh = (total_sec // 3600) % 24
    mm = (total_sec % 3600) // 60
    ss = total_sec % 60
    return f"{hh:02d}:{mm:02d}:{ss:02d}"


def demand_multiplier(phase: Phase) -> float:
    return {
        Phase.WARMUP: 0.45,
        Phase.PRE_PEAK: 0.8,
        Phase.PEAK: 1.35,
        Phase.COOLDOWN: 0.35,
    }[phase]
