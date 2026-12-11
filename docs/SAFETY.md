# Safety

A kettle that can be switched on remotely can scald someone or boil dry. This page says what this
library does to prevent that, what it cannot do, and what you should add yourself.

## What the library guarantees

| Risk | What the library does |
|---|---|
| **Crashing the kettle** | One request at a time, at least 1 s apart (`min_interval`). The kettle's web server has restarted under a burst of quick requests, which switches off heating or hold. Only four request shapes exist in the code, so it cannot probe unknown paths. |
| **Heating with the kettle off its base** | `start_heating()` and `heat()` read the status first and refuse (`SafetyError`) if the temperature reads `nan`, which is how the kettle reports being lifted. |
| **Heating when the kettle reports no water** | Refused if the state is `S_NoWater`, `S_FAIL`, `S_OTA` or unknown. |
| **Running dry after starting** | `heat()` watches the kettle every second and switches it off (`SafetyStop`) if: it is lifted; it reports `S_NoWater`; the temperature rises faster than 3 °C/s over 3 s (a filled kettle manages about 0.4-0.8 °C/s); it rises less than 2 °C in 90 s; it is still heating after 15 minutes; or it restarts. |
| **Dangerous console commands** | Only `ss S_Heat`, `ss S_Off` and `setsetting schedon 0` can be sent. Commands that drive the heater directly (`heaton`, `warmon`, `gpioset` and others), wipe settings, change Wi-Fi or touch firmware are refused before anything leaves your computer. |
| **Bad values** | Targets are limited to 40-100 °C, hold to 0/15/30/45/60, chime to 0-10, altitude to 0-3000 m. Invalid values never reach the kettle. |
| **Silent failures** | Every change is read back. If the kettle doesn't confirm it within a few seconds you get `CommandUncertainError`, and the command is **not** re-sent: replaying a heating command blindly is unsafe. |
| **Unattended scheduled heating** | The library can disable the kettle's schedule but deliberately cannot enable it. |

## What the library cannot do

- **Detect an empty kettle before heating starts.** The kettle has no water-level sensor, and nothing
  in its protocol reports water. Detection happens in the first seconds of heating: the kettle's own
  dry-boil protection (`S_NoWater`) and the library's rate check both catch it, and the element is
  switched off. With `start_heating()` alone (no watching), only the kettle's own protection applies:
  **use `heat()`**.
- **Know how much water there is.** `heat()` estimates it from the heating rate
  (`HeatResult.water_estimate_l`), assuming a 1200 W element and ignoring heat loss. Treat it as a
  rough guide, not a measurement.
- **Stop someone else.** The kettle has no password. Anyone on the same network can send it any
  command, including the dangerous ones this library refuses. See [SECURITY.md](SECURITY.md).
- **Watch after you stop watching.** If you cancel `heat()` (or press Ctrl+C in the command-line
  tool), the kettle carries on as if you had pressed its button: it heats to the target, holds, then
  switches off by its own settings.

## Recommendations for automations

1. **Start heating only when someone is home and the kettle was recently filled.** For example, require
   that the kettle was lifted and put back (temperature went `nan` and back) since it last heated.
2. **Use `heat()`, not `start_heating()`,** so the watchdog runs.
3. **Keep hold short.** Hold keeps the element on; 15 minutes is usually enough.
4. **Notify on `SafetyStop`** and on `S_NoWater`, and don't retry automatically.
5. **Put the kettle on a separate network** that guests can't reach (see [SECURITY.md](SECURITY.md)).
6. **Never call the transport directly** to send commands outside the allowlist.

## Tuning the watchdog

```python
from stagg_ekg_pro import WatchdogLimits

limits = WatchdogLimits(
    max_rise_c_per_s=3.0,   # trip if hotter than this rate over the window
    rate_window_s=3.0,
    no_rise_after_s=90.0,   # trip if it hasn't warmed min_rise_c by then
    min_rise_c=2.0,
    max_duration_s=15 * 60,
)
await kettle.heat(85, limits=limits)
```

Loosen these only if you understand why: they are the only protection the library can add on top of
the kettle's own.

## Tested scenarios

The test suite (`tests/`) runs these against a simulated kettle that models water, heating, lifting
and running dry: normal heating, refusing to start off the base, an empty kettle being stopped,
lifting mid-heat, invalid values never reaching the kettle, and paced requests not rebooting it. On
the real kettle (firmware 1.2.28) we verified reading, settings writes with read-back, clock sync and
command refusal, and heated to 85 °C with a prototype of the watchdog. `heat()` itself has not yet
been run against the real kettle.
