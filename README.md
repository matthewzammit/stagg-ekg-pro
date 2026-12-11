<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.png">
  <img src="assets/banner-light.png" alt="stagg-ekg-pro: control your Fellow Stagg EKG Pro over Wi-Fi. Ask Claude, run a script or set a routine; your kettle does the rest, safely. Live temperature, heat to the degree, every setting, safety checks." width="100%">
</picture>

# stagg-ekg-pro

**Control your Fellow Stagg EKG Pro kettle over Wi-Fi from Python or the command line, with safety
checks built in.**

Read the water temperature, change every setting, and heat to a temperature from Python or the
command line, without the cloud or the Fellow app. Built so it can't crash the kettle, won't start
it off its base, and switches it off if it runs dry.

> Not affiliated with or endorsed by Fellow Industries. This uses an undocumented local interface
> that a firmware update could change. Read [docs/SAFETY.md](docs/SAFETY.md) before automating a
> heating appliance.

## Contents

- [What it can do](#what-it-can-do)
- [Home Assistant](#home-assistant)
- [Install](#install)
- [Command line](#command-line)
- [Use it from Claude](#use-it-from-claude)
- [Python](#python)
- [Safety](#safety)
- [Compatibility](#compatibility)
- [Documentation](#documentation)
- [Development](#development)
- [Credits](#credits)

## What it can do

| | |
|---|---|
| **Read** | Water temperature, target, state (off, heating, hold, no water…), whether it's on its base, heater output, uptime, firmware version |
| **Heat** | Heat to a temperature with a watchdog that switches off if anything looks wrong; switch off |
| **Settings** | Target temperature, units (°C/°F), hold time, pre-boil, chime volume, altitude, clock time and display, language; disable the schedule |
| **Estimate** | Roughly how much water was heated, from the heating rate |
| **Test without a kettle** | A simulated kettle that speaks the same protocol, models water, lifting and running dry |

Every change is read back from the kettle to confirm it took effect.

## Home Assistant

**Coming soon:** a Home Assistant integration built on this library, installable through HACS, with
two dashboard cards: one with every control, and a simple one that looks like the kettle's own
screen.

In the meantime, [stagg-ekg-plus-ha](https://github.com/bramboe/stagg-ekg-plus-ha) by Bram Boersma
is a good local integration for the EKG Pro over Wi-Fi or Bluetooth, and it's actively maintained.
[StaggAssistant](https://github.com/fabiankirchen/staggassistant) is another Wi-Fi option. Both
install through HACS as custom repositories. Neither is part of this project, and their safety
checks differ from the ones described here.

## Install

```bash
pip install stagg-ekg-pro
```

Not on PyPI yet: until then, install from this repository:

```bash
pip install "git+https://github.com/matthewzammit/stagg-ekg-pro"
```

Requires Python 3.12+ and a kettle on firmware 1.2.26 or newer that's connected to your Wi-Fi (set
up once with the Fellow app).

## Command line

Find the kettle's IP address in your router, or by its mDNS name (`_ekg._tcp`). Then:

```bash
export STAGG_EKG_HOST=192.168.1.50

stagg-ekg status          # temperature, target, state, on base
stagg-ekg settings        # every setting
stagg-ekg firmware        # version, and whether it's supported
stagg-ekg heat 85         # heat to 85 °C and watch until it gets there
stagg-ekg off
stagg-ekg set hold 30     # target, units, hold, chime, pre-boil, altitude, clock-mode, language
stagg-ekg sync-clock      # set the kettle clock to this computer's time
stagg-ekg watch           # print the status every 5 s
stagg-ekg --json status   # machine-readable
```

Example:

```text
$ stagg-ekg heat 85
Heating. Ctrl+C stops watching but leaves the kettle heating normally.
   26.8 °C  S_Heat
   ...
   85.0 °C  S_Hold
Reached 85.0 °C in 131 s, about 0.4 L of water
```

## Use it from Claude

**Claude Code** works today: it can run the `stagg-ekg` command for you. Install the library, set
`STAGG_EKG_HOST`, then ask in plain words:

- "What's the kettle at?"
- "Heat the kettle to 85 °C."
- "Set the hold time to 30 minutes."

Claude Code asks before running each command unless you've allowed it, and every safety check above
still applies. To set some ground rules, add this to your `CLAUDE.md`:

```markdown
Kettle: control it only with the `stagg-ekg` command (STAGG_EKG_HOST is set). Before
`stagg-ekg heat`, ask me to confirm the kettle has water and is on its base. Never send requests
to the kettle's HTTP endpoints directly.
```

The last rule matters: the kettle accepts commands from anything on the network, and only this
library's checks keep out the dangerous ones.

**Claude Desktop** (or any other MCP client) can use the kettle through the included MCP server. It
runs on your computer, started by Claude Desktop; nothing is hosted. Add this to Claude Desktop's
config file (Settings → Developer → Edit Config), with your kettle's IP address, and restart it:

```json
{
  "mcpServers": {
    "kettle": {
      "command": "uvx",
      "args": [
        "--from", "stagg-ekg-pro[mcp] @ git+https://github.com/matthewzammit/stagg-ekg-pro",
        "stagg-ekg-mcp"
      ],
      "env": { "STAGG_EKG_HOST": "192.168.1.50" }
    }
  }
}
```

This needs [uv](https://docs.astral.sh/uv/). Claude gets six tools: `kettle_status`,
`kettle_settings`, `heat_kettle`, `stop_kettle`, `change_setting` and `sync_kettle_clock`.

- **Heating needs your say-so.** `heat_kettle` refuses unless Claude passes `water_confirmed`, and
  the server tells Claude to ask you first that the kettle has water and is on its base.
- **Heating is watched in the background.** A heat takes a few minutes, so `heat_kettle` returns
  once heating has started; the watchdog keeps running and `kettle_status` reports how it ended.
  If you quit Claude Desktop mid-heat, the kettle carries on as if you'd pressed its button.

claude.ai in a browser and the Claude mobile app can't reach devices on your home network. For
those, the route will be the [Home Assistant](#home-assistant) integration, which will also let
Home Assistant's Claude voice assistant use the kettle.

## Python

```python
import asyncio
from stagg_ekg_pro import Kettle, SafetyError, SafetyStop


async def main():
    async with Kettle("192.168.1.50") as kettle:
        status = await kettle.status()
        print(status.temperature_c, status.state, status.on_base)

        settings = await kettle.settings()
        print(settings.hold_minutes, settings.units)

        await kettle.set_hold(15)
        await kettle.sync_clock()

        try:
            result = await kettle.heat(85)
            print(f"Ready after {result.seconds:.0f} s")
        except SafetyError as err:  # refused before heating started
            print("Not heating:", err)
        except SafetyStop as stop:  # stopped while heating; the kettle is off
            print("Stopped:", stop.reason, stop)


asyncio.run(main())
```

Pass `session=` to share an existing `aiohttp.ClientSession` (for example Home Assistant's).

Main API:

| Method | |
|---|---|
| `status()` | `Status`: `temperature_c` (None off base), `target_c`, `state`, `on_base`, `heating`, `holding`, `no_water`, `heater_pwm`, `uptime_ms` |
| `settings()` | `Settings`: `units`, `target_c`, `hold_minutes`, `pre_boil`, `chime_volume`, `altitude_m`, `clock_hour`, `clock_minute`, `clock_mode`, `language`, `schedule` |
| `firmware()` / `check_firmware()` | `FirmwareInfo`; the second raises on unsupported versions |
| `heat(target_c=None, limits=None, on_update=None)` | Heat with the watchdog; returns `HeatResult` |
| `start_heating(target_c=None)` / `stop_heating()` | Lower level; `start_heating` doesn't watch |
| `set_target`, `set_units`, `set_hold`, `set_pre_boil`, `set_chime`, `set_altitude`, `set_clock`, `sync_clock`, `set_clock_mode`, `set_language` | Each returns the confirmed `Settings` |
| `disable_schedule()` | Turn off scheduled heating |
| `watch(interval)` | Async iterator of `Status` |
| `water.state` / `water.estimate_l` | Best guess at whether there is water: `present`, `unknown` or `likely_empty` ([how](docs/SAFETY.md#water)) |

Errors: `SafetyError` (refused, nothing sent), `SafetyStop` (stopped mid-heat, kettle switched off),
`CommandUncertainError` (sent but not confirmed; not retried), `LostContactError` (stopped answering
mid-heat for 30 s; the kettle may still be heating), `KettleConnectionError`,
`InvalidResponseError`, `UnsupportedFirmwareError`. All inherit from `KettleError`.

More in [examples/](examples/).

## Safety

In short ([full details](docs/SAFETY.md)):

- **Won't crash the kettle:** one request at a time, at least a second apart.
- **Won't start off the base, out of water, or in a fault state.**
- **Switches off** if the kettle is lifted, runs dry, heats implausibly fast, doesn't warm up, runs too
  long, or restarts.
- **Can't send dangerous commands:** only three console commands are allowed.
- **Won't retry an empty kettle:** after it runs dry, heating is refused until the kettle has been
  lifted (to refill it).
- **Can't detect an empty kettle before heating starts.** There is no water sensor: emptiness is
  caught in the first seconds of heating.

## Compatibility

Tested on the **Stagg EKG Pro, firmware 1.2.28**. The Corvo EKG Pro and Studio Editions share the
same base and likely work but are untested. The Bluetooth-only EKG+ is not compatible. Details and
how to report another model: [docs/COMPATIBILITY.md](docs/COMPATIBILITY.md).

## Documentation

| | |
|---|---|
| [docs/PROTOCOL.md](docs/PROTOCOL.md) | The kettle's local protocol: endpoints, the settings record byte by byte, states, firmware generations, Bluetooth |
| [docs/SAFETY.md](docs/SAFETY.md) | What the library guarantees and what it can't |
| [docs/SECURITY.md](docs/SECURITY.md) | The kettle's (lack of) security, and how to protect it |
| [docs/COMPATIBILITY.md](docs/COMPATIBILITY.md) | Models and firmware |
| [docs/research/](docs/research/) | Raw research notes on the projects this builds on |
| [CHANGELOG.md](CHANGELOG.md) | Release history |

## Development

```bash
git clone https://github.com/matthewzammit/stagg-ekg-pro && cd stagg-ekg-pro
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest            # runs against the simulated kettle; no hardware needed
.venv/bin/ruff check src tests
python -m stagg_ekg_pro.fake --port 8080 --water 0.6   # a fake kettle to develop against
stagg-ekg --host 127.0.0.1:8080 status
```

See [CONTRIBUTING.md](CONTRIBUTING.md).

## Credits

This library stands on reverse-engineering work by
[bramboe](https://github.com/bramboe/stagg-ekg-plus-ha),
[fabiankirchen](https://github.com/fabiankirchen/staggassistant),
[cermakjn](https://github.com/cermakjn/ha-fellow-stagg-ekg-pro),
[tomtastic](https://github.com/tomtastic/homebridge-stagg-ekg-pro/wiki),
[Willmac16](https://github.com/Willmac16/homebridge-kettle) and the contributors to the
[Home Assistant forum thread](https://community.home-assistant.io/t/ble-reverse-engineering-a-fellow-stagg-ekg-pro-kettle/863026).
See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## License

[MIT](LICENSE). "Fellow", "Stagg" and "EKG" are trademarks of Fellow Industries, used here only to
describe compatibility.
