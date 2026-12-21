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
| **Losing contact mid-heat** | If the kettle stops answering while `heat()` is watching (for example, it rejoins Wi-Fi and gets a new address), `heat()` keeps retrying for 30 s and carries on if it comes back. If not, it raises `LostContactError` with the last reading: the kettle may still be heating, and only its own protections apply. This happened on a real kettle; reserve its address in your router. |
| **Dangerous console commands** | Only `ss S_Heat`, `ss S_Off` and `setsetting schedon 0` can be sent. Commands that drive the heater directly (`heaton`, `warmon`, `gpioset` and others), wipe settings, change Wi-Fi or touch firmware are refused before anything leaves your computer. |
| **Boiling without end** | The kettle's sensor can read a degree or two low, so boiling water may never show the target: a real kettle set to 99.5 °C levelled off at 97.8 °C and kept boiling. When the temperature stays level for 10 s within 4 °C of the boiling point with the heat still on, `heat()` switches the kettle off and returns with `boiled` set. It does not then hold: to keep water hot, choose a target a few degrees lower. |
| **Bad values** | Targets are limited to 40-100 °C and lowered to the boiling point at the kettle's altitude setting, hold to 0/15/30/45/60, chime to 0-10, altitude to 0-3000 m. Invalid values never reach the kettle. |
| **Reheating after running dry** | After a stop for running dry (`S_NoWater` or too fast a rise), `kettle.water` reads `likely_empty` and heating is refused (`SafetyError`) until the kettle has been lifted off its base, which refilling it involves. See [Water](#water). |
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

## Water

The kettle has no water sensor, so `Kettle.water` keeps a best guess from what has happened since it
was last filled. Every status read and every `heat()` updates it.

| `kettle.water.state` | When | Heating |
|---|---|---|
| `present` | The last heat finished normally and the kettle hasn't been lifted since. The water is still in it. `kettle.water.estimate_l` holds the rough volume. | Allowed. The safest case. |
| `unknown` | It was lifted since the last heat (refilled, or poured out), or no heat has been seen yet. | Allowed. If it's empty, the kettle's own protection and the watchdog stop it within seconds. |
| `likely_empty` | The last heat stopped for running dry, and it hasn't been lifted since. | Refused until it is lifted. |

So a kettle that was heated and left on its base can be reheated later. A kettle someone forgot to
refill gets a few seconds of heat, then a safety stop, and won't be tried again until someone lifts
it. Lifts are only noticed when the status is read, so keep reading it (`watch()` every few seconds)
while you rely on the guess. The guess lives in memory and starts at `unknown` each time your program
starts.

An earlier version of the example required the kettle to have been lifted and put back before each
heat. That got it backwards: it refused the safest case (water left in an untouched kettle) and let
through the risky one (lifted, poured out, put back empty).

## Recommendations for automations

1. **Start heating only when someone is home,** and tell them if heating was refused or stopped.
2. **Use `heat()`, not `start_heating()`,** so the watchdog runs.
3. **Keep hold short.** Hold keeps the element on; 15 minutes is usually enough.
4. **Notify on `SafetyStop`, `LostContactError`** and `S_NoWater`, and don't retry automatically.
5. **Put the kettle on a separate network** that guests can't reach (see [SECURITY.md](SECURITY.md)).
6. **Never call the transport directly** to send commands outside the allowlist.
7. **Reserve the kettle's IP address** in your router (a DHCP reservation), so it can't move mid-heat.

## Through an AI assistant

The MCP server (`stagg-ekg-mcp`) gives an assistant such as Claude the same checks, plus two of its
own: `heat_kettle` refuses unless the assistant confirms the user said the kettle has water and is
on its base, and the server's instructions tell it to ask first and not to retry after a refusal
or safety stop. The heat watchdog runs in the server's background for as long as the server runs.
The assistant can't reach the kettle's console or any command outside the allowlist.

## Tuning the watchdog

```python
from stagg_ekg_pro import WatchdogLimits

limits = WatchdogLimits(
    max_rise_c_per_s=3.0,  # trip if hotter than this rate over the window
    rate_window_s=3.0,
    no_rise_after_s=90.0,  # trip if it hasn't warmed min_rise_c by then
    min_rise_c=2.0,
    max_duration_s=15 * 60,
    lost_contact_after_s=30.0,  # keep retrying this long if the kettle stops answering
)
await kettle.heat(85, limits=limits)
```

With the default 3 °C/s, a 1200 W kettle trips as "too fast" below roughly 0.1 L of water, so a
nearly empty kettle is treated the same as an empty one.

Loosen these only if you understand why: they are the only protection the library can add on top of
the kettle's own.

## Tested scenarios

The test suite (`tests/`) runs these against a simulated kettle that models water, heating, lifting
and running dry: normal heating, refusing to start off the base, an empty kettle being stopped,
lifting mid-heat, a short and a long loss of contact, invalid values never reaching the kettle, and
paced requests not rebooting it.

On the real kettle (firmware 1.2.28) we verified reading, settings writes with read-back, clock sync
and command refusal. `heat()` was run to 85 °C from about 31 °C: the watchdog stayed quiet through
normal sensor noise (single readings jumping by about 1 °C) while the kettle warmed at roughly
0.4-0.5 °C/s. At about 61 °C the home network dropped out; the kettle rejoined Wi-Fi with a new IP
address and stopped answering at the old one.
That run predates the lost-contact handling: `heat()` ended with a timeout error while the kettle went
on to 85 °C and held, as designed by its firmware. The retry and `LostContactError` behaviour was
added in response and is covered by the simulator tests; it hasn't been exercised on the real kettle
yet. A second run (40 °C towards 85 °C) was switched off from another program at 58.5 °C to test
stopping: the kettle went to `S_Off` at once, and `heat()` reported it as switched off before
reaching the target, peaking at about 1.4 °C/s with the watchdog quiet. A third run went all the
way: 39 °C to 85.8 °C in 52 s with very little water in the kettle (about 0.13 L by the estimate),
peaking at 2.15 °C/s, then holding. The empty-kettle case is tested only in the simulator,
deliberately.
