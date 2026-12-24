# src/qadalys/domain/codes.py
from enum import StrEnum


class VehicleClass(StrEnum):
    CAR = "car"
    TRUCK = "truck"
    BUS = "bus"
    EMERGENCY = "emergency"
    MOTO = "moto"


class Phase(StrEnum):
    WARMUP = "warmup"
    PRE_PEAK = "pre_peak"
    PEAK = "peak"
    COOLDOWN = "cooldown"


class ViolationCode(StrEnum):
    BUS_LANE_RIDE = "BUS_LANE_RIDE"
    BUS_LANE_SPEED = "BUS_LANE_SPEED"
    FAKE_RIGHT_TURN = "FAKE_RIGHT_TURN"
    SPOOF_SIGNAL = "SPOOF_SIGNAL"
    BUS_LANE_CUT_IN = "BUS_LANE_CUT_IN"
    BUS_LANE_EXIT_CROSS = "BUS_LANE_EXIT_CROSS"
    RED_LIGHT_BUS_LANE_ESCAPE = "RED_LIGHT_BUS_LANE_ESCAPE"
    BOX_BLOCKER = "BOX_BLOCKER"
    NO_HAZARD_STOP = "NO_HAZARD_STOP"


EXEMPT_CLASSES = {VehicleClass.BUS, VehicleClass.EMERGENCY}
