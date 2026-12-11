# Changelog

## 0.1.2 (2026-12-11)

- No code changes. Released with a signed build record, which 0.1.1 went out without while
  Sigstore was down.
- docs/SAFETY.md records full `heat()` runs on a real kettle, and the minimum water (about 0.1 L)
  the fast-rise check allows.

## 0.1.1 (2026-12-11)

- `HeatResult.reached`: a heat that was switched off before reaching its target is no longer
  reported as reached, in the command line, the MCP server or the result itself.

## 0.1.0 (2026-12-11)

First version.

- Read live status (`/temp`) and the settings record (`/api`), and the firmware page.
- Change target, units, hold, pre-boil, chime, altitude, clock, clock display and language, each
  confirmed by reading back.
- Start and stop heating; `heat()` with a safety watchdog (lifted, no water, too fast, no rise,
  timeout, restart).
- `heat()` rides out short losses of contact (30 s by default) and otherwise raises
  `LostContactError`, which says the kettle may still be heating.
- `Kettle.water`: a best guess at whether there is water (`present`, `unknown`, `likely_empty`).
  Heating is refused after a dry stop until the kettle has been lifted.
- Request pacing (one at a time, 1 s apart) and a console-command allowlist.
- `stagg-ekg` command-line tool.
- `stagg-ekg-mcp`: an MCP server for Claude Desktop and other MCP clients (`pip install
  "stagg-ekg-pro[mcp]"`). Heating needs the user's confirmation and is watched in the background.
- Simulated kettle for tests and development.
- Protocol, safety, security and compatibility documentation.
- Tested on a Stagg EKG Pro running firmware 1.2.28.
