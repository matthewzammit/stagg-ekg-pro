"""Safety rules: which console commands may be sent, when heating may start, and when it must stop.

What this module can and cannot know is documented in docs/SAFETY.md. In short: the kettle has no
water-level sensor, so an empty kettle cannot be detected before heating starts. The kettle's own
dry-boil protection and the heating-rate check below catch it within seconds of starting.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .errors import SafetyError
from .models import FAULT_STATES, State, Status

TARGET_MIN_C = 40.0
TARGET_MAX_C = 100.0

# The only console commands this library sends. Anything else is refused before it leaves the process.
ALLOWED_COMMANDS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ss S_Heat"),
    re.compile(r"ss S_Off"),
    re.compile(r"setsetting schedon 0"),  # disables the schedule; enabling it is deliberately not offered
)

# Known console commands that bypass the firmware's own safety logic, wipe configuration, reboot,
# or change firmware. Listed so the refusal message can say why; they are refused like any other
# command outside ALLOWED_COMMANDS.
DANGEROUS_COMMANDS = frozenset(
    {
        "heaton",
        "heatoff",
        "warmon",
        "warmoff",
        "warmduty",
        "gpioset",
        "set_period",
        "max_duty",
        "min_duty",
        "reset",
        "clrsettings",
        "wifierase",
        "wifioff",
        "provreset",
        "wifisap",
        "wifista",
        "wifistassid",
        "wifistapw",
        "wifisappw",
        "eraseotherpart",
        "setpart",
        "httpfw",
        "httpdwn",
        "bledis",
        "adcsamples",
        "rmtflt",
        "incticks",
        "statesave",
    }
)


def check_command(command: str) -> str:
    """Return the command if it is on the allowlist, otherwise raise SafetyError."""
    if any(pattern.fullmatch(command) for pattern in ALLOWED_COMMANDS):
        return command
    word = command.split(" ", 1)[0].lower()
    why = (
        "it bypasses kettle safety or changes firmware/configuration"
        if word in DANGEROUS_COMMANDS
        else ("it is not on the allowlist")
    )
    raise SafetyError(f"Refusing console command {command!r}: {why}")


def check_target(celsius: float) -> float:
    if not TARGET_MIN_C <= celsius <= TARGET_MAX_C:
        raise SafetyError(f"Target {celsius} °C is outside {TARGET_MIN_C:g}-{TARGET_MAX_C:g} °C")
    return round(celsius * 2) / 2  # the kettle stores half degrees


def preflight(status: Status) -> None:
    """Raise SafetyError if heating must not start from this status."""
    if not status.on_base:
        raise SafetyError("The kettle is off its base")
    if status.state is State.NO_WATER:
        raise SafetyError("The kettle reports no water")
    if status.state in FAULT_STATES:
        raise SafetyError(f"The kettle is in state {status.raw_state}")
    if status.state is State.UNKNOWN:
        raise SafetyError(f"The kettle reports an unknown state {status.raw_state!r}")


@dataclass
class WatchdogLimits:
    max_rise_c_per_s: float = 3.0
    """A filled kettle warms about 0.4-0.8 °C/s. Much faster means little water over the element."""
    rate_window_s: float = 3.0
    no_rise_after_s: float = 90.0
    min_rise_c: float = 2.0
    max_duration_s: float = 15 * 60
    lost_contact_after_s: float = 30.0
    """How long heat() keeps retrying when the kettle stops answering (for example, while it rejoins
    Wi-Fi) before giving up with LostContactError."""
    boil_window_s: float = 10.0
    """Water that is still being heated but has stopped getting warmer for this long is boiling."""
    boil_max_rise_c: float = 0.3
    boil_not_before_s: float = 20.0
    """The reading also stays level for about 10 s after the heat starts, so don't judge too early."""
    boil_margin_c: float = 4.0
    """How far below the boiling point the kettle's sensor may read while the water boils."""


@dataclass
class HeatWatchdog:
    """Feed it every status reading while heating; it returns a stop reason, or None to carry on.

    Reasons: "lifted", "no_water", "fault", "restarted", "too_fast", "no_rise", "timeout".
    """

    start: Status
    started_at: float
    limits: WatchdogLimits = field(default_factory=WatchdogLimits)
    peak_rate_c_per_s: float = 0.0
    _history: list[tuple[float, float]] = field(default_factory=list)

    def check(self, status: Status, now: float) -> tuple[str, str] | None:
        elapsed = now - self.started_at
        if not status.on_base:
            return "lifted", "The kettle was lifted off its base"
        if status.state is State.NO_WATER:
            return "no_water", "The kettle reports no water"
        if status.state in FAULT_STATES or status.state is State.UNKNOWN:
            return "fault", f"The kettle entered state {status.raw_state}"
        if (
            status.uptime_ms is not None
            and self.start.uptime_ms is not None
            and status.uptime_ms < self.start.uptime_ms
        ):
            return "restarted", "The kettle restarted while heating"

        assert status.temperature_c is not None
        self._history.append((now, status.temperature_c))
        keep_s = max(self.limits.rate_window_s, self.limits.boil_window_s * 2, 30)
        self._history = [(t, c) for t, c in self._history if now - t <= keep_s]
        window = [(t, c) for t, c in self._history if now - t <= self.limits.rate_window_s + 0.5]
        if len(window) >= 2 and window[-1][0] - window[0][0] >= self.limits.rate_window_s * 0.6:
            rate = (window[-1][1] - window[0][1]) / (window[-1][0] - window[0][0])
            self.peak_rate_c_per_s = max(self.peak_rate_c_per_s, rate)
            if rate > self.limits.max_rise_c_per_s:
                return "too_fast", (
                    f"Heating at {rate:.1f} °C/s, faster than a kettle with enough water can heat"
                )

        assert self.start.temperature_c is not None
        rise = status.temperature_c - self.start.temperature_c
        if (
            elapsed > self.limits.no_rise_after_s
            and rise < self.limits.min_rise_c
            and status.temperature_c < status.target_c - 1
        ):
            return "no_rise", f"Only {rise:.1f} °C warmer after {elapsed:.0f} s"
        if elapsed > self.limits.max_duration_s:
            return "timeout", f"Still heating after {elapsed / 60:.0f} minutes"
        return None

    def boiling(self, status: Status, now: float, boiling_point_c: float) -> bool:
        """True once the temperature has levelled off close to the boiling point with the heat still on.

        The kettle's sensor can read a degree or two low, so boiling water may never show the target:
        a real kettle set to 99.5 °C levelled off at 97.8 °C and kept boiling. Call after `check()`.
        """
        if status.state not in (State.HEAT, State.STARTUP_TO_TEMP) or status.temperature_c is None:
            return False
        if now - self.started_at < self.limits.boil_not_before_s:
            return False
        if status.temperature_c < boiling_point_c - self.limits.boil_margin_c:
            return False
        earlier = [c for t, c in self._history if now - t >= self.limits.boil_window_s]
        return bool(earlier) and abs(status.temperature_c - earlier[-1]) < self.limits.boil_max_rise_c


def estimate_water_litres(rate_c_per_s: float, element_watts: float = 1200.0) -> float | None:
    """Rough water volume from the steepest heating rate. Ignores heat loss, so it reads a bit high.

    Assumes a 1200 W element; pass the wattage printed on your kettle's base if it differs.
    """
    if rate_c_per_s <= 0.05:
        return None
    return element_watts / (4186 * rate_c_per_s)
