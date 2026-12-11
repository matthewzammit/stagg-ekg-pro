"""Read the kettle, change a setting, sync its clock.

python examples/basic.py 192.168.1.50
"""

import asyncio
import sys

from stagg_ekg_pro import Kettle


async def main(host: str) -> None:
    async with Kettle(host) as kettle:
        info = await kettle.check_firmware()
        print(f"Firmware {info.version}")

        status = await kettle.status()
        if status.on_base:
            print(f"Water {status.temperature_c:.1f} °C, target {status.target_c:.1f} °C, {status.raw_state}")
        else:
            print("Kettle is off its base")

        settings = await kettle.settings()
        print(
            f"Hold {settings.hold_minutes} min, chime {settings.chime_volume}, units {settings.units.value}"
        )

        settings = await kettle.sync_clock()
        print(f"Clock set to {settings.clock_hour:02d}:{settings.clock_minute:02d}")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
