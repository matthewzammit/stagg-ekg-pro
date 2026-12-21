<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/matthewzammit/stagg-ekg-pro/main/assets/banner-dark.png">
  <img src="https://raw.githubusercontent.com/matthewzammit/stagg-ekg-pro/main/assets/banner-light.png" alt="stagg-ekg-pro: control your Fellow Stagg EKG Pro over Wi-Fi. Ask Claude, run a script or set a routine; your kettle does the rest, safely. Live temperature, heat to the degree, every setting, safety checks." width="100%">
</picture>

# stagg-ekg-pro

**Control your Fellow Stagg EKG Pro over your own Wi-Fi.**

Have water at 94 °C for your pour-over without walking to the kettle. Ask Claude, run a script, or
start it from a routine. See the water temperature, change every setting and switch it off, all
on your home network, without the cloud or the Fellow app.

It's made for a kettle, so safety comes first. It won't heat the kettle when it's off its base, and
it switches the kettle off if someone lifts it or it runs dry. It also sends requests slowly enough
not to crash it.

**Works with Home Assistant.** Our own integration, [ha-stagg-ekg-pro](https://github.com/matthewzammit/ha-stagg-ekg-pro),
puts the kettle on your dashboards and in your automations. [More below](#home-assistant).

> Not affiliated with or endorsed by Fellow Industries. "Fellow", "Stagg" and "EKG" are their
> trademarks, and the kettle photo in the header is Fellow's own product image, used only to show
> which kettle this works with. It uses commands Fellow doesn't publish, so
> a firmware update could break it. Read [docs/SAFETY.md](https://github.com/matthewzammit/stagg-ekg-pro/blob/main/docs/SAFETY.md) before you automate a
> kettle.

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
| **See** | Water temperature, target, what it's doing (off, heating, holding, no water), whether it's on its base, firmware version, heater output and uptime |
| **Heat** | Heat to the exact degree and watch it the whole way. It switches off if anything looks wrong. |
| **Settings** | Target temperature, °C or °F, hold time, pre-boil, chime volume, altitude, clock and clock style, language. You can also turn off the schedule. |
| **Water** | A rough idea of how much water you heated, and whether there's likely still water in it |
| **Claude** | Ask in plain words from Claude Code or Claude Desktop |
| **Test without a kettle** | A pretend kettle on your computer that behaves like the real one, including lifting and running dry |

After every change, it reads the kettle again to check the change stuck.

## Home Assistant

We also make the Home Assistant integration:
**[ha-stagg-ekg-pro](https://github.com/matthewzammit/ha-stagg-ekg-pro)**. It's built on this
library, so every heat started from Home Assistant gets the same safety checks.

- Home Assistant finds the kettle on your network by itself.
- Heat it from a dashboard, an automation, your phone or a voice assistant.
- Three dashboard cards come with it: the kettle's own screen, a brew card for a tablet, and one
  with every setting.
- Get a notification on your phone when the water's ready.

Install it through [HACS](https://hacs.xyz) as a custom repository. The steps are in
[its README](https://github.com/matthewzammit/ha-stagg-ekg-pro#install).

<img src="https://raw.githubusercontent.com/matthewzammit/ha-stagg-ekg-pro/main/assets/screenshots/dashboard.png" alt="A Home Assistant dashboard with the brew card heating to 94 °C, the card with every setting, a water temperature graph and the round screen card" width="100%">

<table>
  <tr>
    <td width="70%"><img src="https://raw.githubusercontent.com/matthewzammit/ha-stagg-ekg-pro/main/assets/screenshots/tablet.png" alt="The brew card on a tablet, next to a water temperature graph"></td>
    <td width="30%"><img src="https://raw.githubusercontent.com/matthewzammit/ha-stagg-ekg-pro/main/assets/screenshots/phone.png" alt="The brew card in the Home Assistant app on a phone"></td>
  </tr>
</table>

## Install

```bash
pip install stagg-ekg-pro
```

Add `[mcp]` (`pip install "stagg-ekg-pro[mcp]"`) for the Claude Desktop server.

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

A real heat on the kettle:

<img src="https://raw.githubusercontent.com/matthewzammit/stagg-ekg-pro/main/assets/terminal-heat.png" alt="stagg-ekg heat 85: the water climbs from 39 °C to 85.8 °C, then: Reached 85.8 °C in 52 s, about 0.1 L of water" width="640">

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
        "--from", "stagg-ekg-pro[mcp]",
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
those, use the [Home Assistant](#home-assistant) integration, then control the kettle from the
Home Assistant app on your phone.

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
| `settings()` | `Settings`: `units`, `target_c`, `hold_minutes`, `pre_boil`, `chime_volume`, `altitude_m`, `clock_hour`, `clock_minute`, `clock_mode`, `language`, `schedule`, `max_target_c` (boiling at the altitude setting) |
| `firmware()` / `check_firmware()` | `FirmwareInfo`; the second raises on unsupported versions |
| `heat(target_c=None, limits=None, on_update=None)` | Heat with the watchdog; returns `HeatResult`. Boiling ends the heat and sets `boiled` |
| `start_heating(target_c=None)` / `stop_heating()` | Lower level; `start_heating` doesn't watch |
| `set_target`, `set_units`, `set_hold`, `set_pre_boil`, `set_chime`, `set_altitude`, `set_clock`, `sync_clock`, `set_clock_mode`, `set_language` | Each returns the confirmed `Settings` |
| `disable_schedule()` | Turn off scheduled heating |
| `watch(interval)` | Async iterator of `Status` |
| `water.state` / `water.estimate_l` | Best guess at whether there is water: `present`, `unknown` or `likely_empty` ([how](https://github.com/matthewzammit/stagg-ekg-pro/blob/main/docs/SAFETY.md#water)) |

Errors: `SafetyError` (refused, nothing sent), `SafetyStop` (stopped mid-heat, kettle switched off),
`CommandUncertainError` (sent but not confirmed; not retried), `LostContactError` (stopped answering
mid-heat for 30 s; the kettle may still be heating), `KettleConnectionError`,
`InvalidResponseError`, `UnsupportedFirmwareError`. All inherit from `KettleError`.

More in [examples/](https://github.com/matthewzammit/stagg-ekg-pro/tree/main/examples/).

## Safety

In short ([full details](https://github.com/matthewzammit/stagg-ekg-pro/blob/main/docs/SAFETY.md)):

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
how to report another model: [docs/COMPATIBILITY.md](https://github.com/matthewzammit/stagg-ekg-pro/blob/main/docs/COMPATIBILITY.md).

## Documentation

| | |
|---|---|
| [docs/PROTOCOL.md](https://github.com/matthewzammit/stagg-ekg-pro/blob/main/docs/PROTOCOL.md) | The kettle's local protocol: endpoints, the settings record byte by byte, states, firmware generations, Bluetooth |
| [docs/SAFETY.md](https://github.com/matthewzammit/stagg-ekg-pro/blob/main/docs/SAFETY.md) | What the library guarantees and what it can't |
| [docs/SECURITY.md](https://github.com/matthewzammit/stagg-ekg-pro/blob/main/docs/SECURITY.md) | The kettle's (lack of) security, and how to protect it |
| [docs/COMPATIBILITY.md](https://github.com/matthewzammit/stagg-ekg-pro/blob/main/docs/COMPATIBILITY.md) | Models and firmware |
| [docs/research/](https://github.com/matthewzammit/stagg-ekg-pro/tree/main/docs/research/) | Raw research notes on the projects this builds on |
| [CHANGELOG.md](https://github.com/matthewzammit/stagg-ekg-pro/blob/main/CHANGELOG.md) | Release history |

## Development

```bash
git clone https://github.com/matthewzammit/stagg-ekg-pro && cd stagg-ekg-pro
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest            # runs against the simulated kettle; no hardware needed
.venv/bin/ruff check src tests
python -m stagg_ekg_pro.fake --port 8080 --water 0.6   # a fake kettle to develop against
stagg-ekg --host 127.0.0.1:8080 status
```

See [CONTRIBUTING.md](https://github.com/matthewzammit/stagg-ekg-pro/blob/main/CONTRIBUTING.md).

## Credits

This library stands on reverse-engineering work by
[bramboe](https://github.com/bramboe/stagg-ekg-plus-ha),
[fabiankirchen](https://github.com/fabiankirchen/staggassistant),
[cermakjn](https://github.com/cermakjn/ha-fellow-stagg-ekg-pro),
[tomtastic](https://github.com/tomtastic/homebridge-stagg-ekg-pro/wiki),
[Willmac16](https://github.com/Willmac16/homebridge-kettle) and the contributors to the
[Home Assistant forum thread](https://community.home-assistant.io/t/ble-reverse-engineering-a-fellow-stagg-ekg-pro-kettle/863026).
See [THIRD_PARTY_NOTICES.md](https://github.com/matthewzammit/stagg-ekg-pro/blob/main/THIRD_PARTY_NOTICES.md).

## License

[MIT](https://github.com/matthewzammit/stagg-ekg-pro/blob/main/LICENSE), for our code and docs only.

"Fellow", "Stagg" and "EKG" are trademarks of Fellow Industries, Inc. The kettle in the header
images and the social preview is Fellow's product photo, © Fellow Industries, Inc. Both remain
Fellow's property, are used here only to say which kettle this works with, and are not covered by
the MIT licence. If you're from Fellow and would like anything changed, please
[open an issue](https://github.com/matthewzammit/stagg-ekg-pro/issues).
