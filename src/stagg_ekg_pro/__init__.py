"""Unofficial, safety-first local control of the Fellow Stagg EKG Pro kettle over Wi-Fi.

    async with Kettle("192.168.1.50") as kettle:
        print(await kettle.status())
        result = await kettle.heat(85)

Not affiliated with or endorsed by Fellow Industries. See docs/SAFETY.md before automating heating.
"""

from .client import HeatResult, Kettle
from .errors import (
    CommandUncertainError,
    InvalidResponseError,
    KettleConnectionError,
    KettleError,
    KettleTimeoutError,
    LostContactError,
    SafetyError,
    SafetyStop,
    UnsupportedFirmwareError,
)
from .models import (
    ClockMode,
    FirmwareInfo,
    Language,
    Schedule,
    Settings,
    State,
    Status,
    Units,
    boiling_point_c,
)
from .safety import WatchdogLimits, estimate_water_litres
from .water import Water, WaterTracker

__version__ = "0.2.0"

__all__ = [
    "ClockMode",
    "CommandUncertainError",
    "FirmwareInfo",
    "HeatResult",
    "InvalidResponseError",
    "Kettle",
    "KettleConnectionError",
    "KettleError",
    "KettleTimeoutError",
    "Language",
    "LostContactError",
    "SafetyError",
    "SafetyStop",
    "Schedule",
    "Settings",
    "State",
    "Status",
    "Units",
    "UnsupportedFirmwareError",
    "WatchdogLimits",
    "Water",
    "WaterTracker",
    "boiling_point_c",
    "estimate_water_litres",
]
