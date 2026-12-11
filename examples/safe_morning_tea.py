"""Heat only if the kettle was lifted and put back since it last heated.

The kettle can't sense water, but lifting it off the base is what you do to fill it. This script
watches for that, then heats when asked. Run it in the background and send it SIGUSR1 (or adapt the
trigger to your own: a button, a schedule, a Home Assistant automation).

    python examples/safe_morning_tea.py 192.168.1.50 80
"""

import asyncio
import signal
import sys

from stagg_ekg_pro import Kettle, LostContactError, SafetyError, SafetyStop


async def main(host: str, target: float) -> None:
    refilled = False
    heat_requested = asyncio.Event()
    asyncio.get_running_loop().add_signal_handler(signal.SIGUSR1, heat_requested.set)

    async with Kettle(host) as kettle:
        print("Watching. Lift and replace the kettle after filling it; send SIGUSR1 to heat.")
        was_on_base = True
        async for status in kettle.watch(interval=5):
            if was_on_base and not status.on_base:
                print("Kettle lifted")
            if not was_on_base and status.on_base:
                print("Kettle back on its base: treating it as refilled")
                refilled = True
            was_on_base = status.on_base

            if heat_requested.is_set():
                heat_requested.clear()
                if not refilled:
                    print("Not heating: the kettle hasn't been lifted and replaced since it last heated")
                    continue
                try:
                    result = await kettle.heat(target)
                    print(f"Tea water ready: {result.status.temperature_c:.1f} °C in {result.seconds:.0f} s")
                except SafetyError as err:
                    print("Not heating:", err)
                except SafetyStop as stop:
                    print(f"Safety stop ({stop.reason}): {stop}. The kettle is off.")
                except LostContactError as err:
                    print(f"Lost contact: {err}")
                refilled = False


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 80.0))
