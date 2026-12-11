# Changelog

## 0.1.0 (unreleased)

First version.

- Read live status (`/temp`) and the settings record (`/api`), and the firmware page.
- Change target, units, hold, pre-boil, chime, altitude, clock, clock display and language, each
  confirmed by reading back.
- Start and stop heating; `heat()` with a safety watchdog (lifted, no water, too fast, no rise,
  timeout, restart).
- Request pacing (one at a time, 1 s apart) and a console-command allowlist.
- `stagg-ekg` command-line tool.
- Simulated kettle for tests and development.
- Protocol, safety, security and compatibility documentation.
- Tested on a Stagg EKG Pro running firmware 1.2.28.
