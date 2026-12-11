"""Heat on request, keeping track of whether the kettle has water.

The kettle can't sense water, so the library keeps a best guess (`kettle.water`) from what has
happened since it was last filled:

- present: the last heat finished normally and the kettle hasn't been lifted since, so the water
  is still in it. Reheating is safe.
- unknown: it was lifted since (refilled, or poured out). Heating is allowed: if it turns out to be
  empty, the kettle's own dry-boil protection and the heat() watchdog stop it within seconds.
- likely_empty: the last heat stopped because it ran dry. Heating is refused until someone lifts
  the kettle, which is what refilling it involves.

Run it in the background and send it SIGUSR1 to heat (or adapt the trigger to your own: a button,
a schedule, a Home Assistant automation).

    python examples/safe_morning_tea.py 192.168.1.50 80
"""

import asyncio
import signal
import sys

from stagg_ekg_pro import Kettle, LostContactError, SafetyError, SafetyStop


async def main(host: str, target: float) -> None:
    heat_requested = asyncio.Event()
    asyncio.get_running_loop().add_signal_handler(signal.SIGUSR1, heat_requested.set)

    async with Kettle(host) as kettle:
        print("Watching. Send SIGUSR1 to heat.")
        last_water = None
        # Reading the status every few seconds keeps the water guess current (it notices lifts).
        async for _status in kettle.watch(interval=5):
            if kettle.water.state != last_water:
                last_water = kettle.water.state
                print(f"Water: {last_water}")

            if not heat_requested.is_set():
                continue
            heat_requested.clear()
            try:
                result = await kettle.heat(target)
                print(f"Tea water ready: {result.status.temperature_c:.1f} °C in {result.seconds:.0f} s")
            except SafetyError as err:  # refused before anything was sent, e.g. empty after a dry stop
                print("Not heating:", err)
            except SafetyStop as stop:
                print(f"Safety stop ({stop.reason}): {stop}. The kettle is off.")
            except LostContactError as err:
                print(f"Lost contact: {err}")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 80.0))
