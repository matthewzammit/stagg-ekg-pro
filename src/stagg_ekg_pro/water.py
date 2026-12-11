"""A best guess at whether the kettle has water, from what it has done since it was last filled.

The kettle has no water sensor. What it can tell us is whether it is on its base, and how its last
heat went. From those:

- A heat that finished normally means there was water, and if the kettle hasn't been lifted since,
  it is still there (less a little steam). That is the safest moment to heat again.
- A heat stopped for running dry means the kettle is probably empty, and stays so until someone
  lifts it (to refill it).
- Lifting the kettle means anything could have happened: it was refilled, or poured out.

The guess only refuses one thing: heating again after a dry stop, until the kettle has been lifted.
Everything else is still caught by the kettle's own dry-boil protection and the heat() watchdog.
Lifts are only seen when the status is read, so keep reading it (for example with `watch()`) for
the guess to stay current.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from .errors import SafetyError
from .models import State, Status

DRY_STOP_REASONS = frozenset({"no_water", "too_fast"})


class Water(StrEnum):
    PRESENT = "present"
    """The last heat finished normally and the kettle hasn't been lifted since."""
    UNKNOWN = "unknown"
    """Lifted since the last heat, or no heat seen yet."""
    LIKELY_EMPTY = "likely_empty"
    """The last heat stopped because the kettle seemed dry, and it hasn't been lifted since."""


@dataclass
class WaterTracker:
    """Keeps the best guess. `Kettle` owns one (`kettle.water`) and feeds it automatically."""

    state: Water = Water.UNKNOWN
    estimate_l: float | None = None
    """Rough volume from the last normal heat, while the state is PRESENT."""

    def observe(self, status: Status) -> Water:
        """Update from a status reading."""
        if not status.on_base:
            self._set(Water.UNKNOWN)
        elif status.state is State.NO_WATER:
            self._set(Water.LIKELY_EMPTY)
        return self.state

    def heated(self, estimate_l: float | None) -> None:
        """A heat finished normally."""
        self._set(Water.PRESENT, estimate_l)

    def stopped(self, reason: str) -> None:
        """A heat was stopped by the watchdog for `reason` (see HeatWatchdog)."""
        if reason in DRY_STOP_REASONS:
            self._set(Water.LIKELY_EMPTY)
        elif reason == "lifted":
            self._set(Water.UNKNOWN)

    def check_can_heat(self) -> None:
        """Raise SafetyError if the kettle is probably still empty after a dry stop."""
        if self.state is Water.LIKELY_EMPTY:
            raise SafetyError(
                "The last heat stopped because the kettle seemed empty. Lift it off its base, "
                "refill it and put it back before heating again."
            )

    def _set(self, state: Water, estimate_l: float | None = None) -> None:
        self.state = state
        self.estimate_l = estimate_l if state is Water.PRESENT else None
