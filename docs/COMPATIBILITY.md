# Compatibility

## Kettles

The smart part of an EKG Pro is its base: it holds the controller, display, Wi-Fi and Bluetooth. The
kettle body sitting on it has no electronics. Kettles that share the base and firmware should behave
the same, but only one has been tested.

| Kettle | Status | Notes |
|---|---|---|
| **Stagg EKG Pro** | ✅ Tested | Firmware 1.2.28, December 2026 |
| Stagg EKG Pro Studio Edition | Likely | Same product line; different materials. Untested |
| Corvo EKG Pro | Likely | Sold as an EKG Pro; untested. Please report |
| Corvo EKG Pro Studio Edition | Likely | As above |
| Clyde Electric Kettle | Unknown | Different base. Unknown whether it has Wi-Fi |
| Stagg EKG+ | ❌ Not compatible | Bluetooth only, with a different protocol. See [levi/stagg-ekg-plus-ha](https://github.com/levi/stagg-ekg-plus-ha) |
| Stagg EKG (original) | ❌ No connectivity | Nothing to connect to |

Nothing in the protocol identifies the model, so the library can't detect it. If you test another
model, please [open an issue](../CONTRIBUTING.md#reporting-a-kettle) with the output of:

```bash
stagg-ekg --host <ip> firmware
stagg-ekg --host <ip> --json status
stagg-ekg --host <ip> --json settings
```

## Firmware

| Firmware | Status |
|---|---|
| 1.2.28 | ✅ Tested |
| 1.2.26 | Expected to work (same endpoints, reported by other projects) |
| 1.2.24 | ❌ Not supported (local readings were silenced) |
| 1.1.x | ❌ Not supported (uses text console output instead of `/temp` and `/api`) |

`Kettle.check_firmware()` refuses anything older than 1.2.26 and logs a warning for untested versions.

The kettle updates its firmware automatically when it's on Wi-Fi. A future update could change or
remove these endpoints; if the library stops working after an update, please report the version.

## Python

Python 3.12 or newer. The only dependency is `aiohttp`, so the library can share Home Assistant's
HTTP session.
