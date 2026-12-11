# Contributing

Thanks for helping. Two things matter most here: **reports from other kettles and firmware versions**,
and **not making the kettle less safe**.

## Reporting a kettle

If you have a model or firmware version not listed in [docs/COMPATIBILITY.md](docs/COMPATIBILITY.md),
open an issue with the "Kettle report" template and paste the output of:

```bash
stagg-ekg --host <ip> firmware
stagg-ekg --host <ip> --json status
stagg-ekg --host <ip> --json settings
```

These commands only read; they change nothing on the kettle.

## Changing the code

```bash
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest
.venv/bin/ruff check src tests && .venv/bin/ruff format --check src tests
```

Tests run against the simulated kettle in `src/stagg_ekg_pro/fake.py`. If you learn something new
about the real kettle, teach the simulator too, and add the real bytes or JSON you captured to the tests.

Rules for changes:

- **Never add a console command to the allowlist** that drives hardware directly, changes Wi-Fi or
  firmware, wipes settings or reboots. See the list in `safety.py`.
- **Never send requests faster than `min_interval`,** and don't add new request paths without a
  reason documented in [docs/PROTOCOL.md](docs/PROTOCOL.md).
- **Every write must be read back,** and must not be retried automatically.
- **Mark the source of protocol facts** in PROTOCOL.md (verified on which firmware, or which project).
- **Don't test heating on a kettle without water in it.**

## Security

Report problems in this library privately (GitHub "Security" tab). Problems in the kettle itself go to
Fellow first; see [docs/SECURITY.md](docs/SECURITY.md).
