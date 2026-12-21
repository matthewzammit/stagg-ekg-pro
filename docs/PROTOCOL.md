# Fellow Stagg EKG Pro local protocol

This is a reference for the kettle's local interfaces, written so you can implement a client without
reading anyone's code. It covers Wi-Fi (HTTP) in full and Bluetooth (BLE) in outline.

Fellow does not publish this protocol. Everything here comes from observation and from the projects
credited in [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md). Each fact carries a source tag:

| Tag | Meaning |
|---|---|
| **✓ 1.2.28** | Verified by this project on a Stagg EKG Pro running firmware 1.2.28 (December 2026) |
| **1.2.26** | Reported by other projects on firmware 1.2.26; not contradicted on 1.2.28 |
| **1.1.x** | Reported on older firmware; may not apply to 1.2.x |
| **unverified** | Seen in one source only, or inferred |

> **Before you send anything:** the kettle has no authentication, and its web server is small. Send at
> most one request at a time and no more than about one per second. A burst of rapid requests has
> made a kettle restart, which switches off any heating or hold in progress (✓ 1.2.28).

## Contents

1. [Finding the kettle](#1-finding-the-kettle)
2. [HTTP overview](#2-http-overview)
3. [Live status: `GET /temp`](#3-live-status-get-temp)
4. [Settings record: `GET` / `POST /api`](#4-settings-record-get--post-api)
5. [Console: `GET /cli`](#5-console-get-cli)
6. [Firmware page: `GET /`](#6-firmware-page-get-)
7. [States](#7-states)
8. [Firmware generations](#8-firmware-generations)
9. [Bluetooth](#9-bluetooth)
10. [What the kettle cannot tell you](#10-what-the-kettle-cannot-tell-you)
11. [Open questions](#11-open-questions)

## 1. Finding the kettle

- **mDNS:** the kettle advertises `_ekg._tcp` with instance name `EKG` (✓ 1.2.28). Its hostname is
  `EKG-xx-xx-xx`, the last three bytes of its MAC (1.2.26).
- **Bluetooth:** it advertises the name `EKG-xx-xx-xx` and the service UUID
  `021a9004-0382-4aea-bff4-6b3f1c5adfb4`, which is the Wi-Fi provisioning service (✓ 1.2.28).
- **DHCP:** the address changes between restarts on many routers (✓ 1.2.28). Reserve one in your
  router, or look the kettle up by MAC or mDNS each time.

## 2. HTTP overview

Plain HTTP on port 80, no authentication, no TLS.

| Request | Purpose | Since |
|---|---|---|
| `GET /temp` | Live status as JSON | 1.2.26 (✓ 1.2.28) |
| `GET /api?i=0,p=0,d=0,t=3,s=1` | Settings as a 17-byte binary record | 1.2.26 (✓ 1.2.28) |
| `POST /api?i=0,p=0,d=0,t=3,s=1` | Change settings (17-byte record in the body) | 1.2.26 (✓ 1.2.28) |
| `GET /cli?cmd=<command>` | Run a console command | all (✓ 1.2.28) |
| `GET /` | Firmware version page | all (✓ 1.2.28) |
| `GET /upload`, `POST /uploadfw` | Firmware upload page and upload target | all (see [SECURITY.md](SECURITY.md)) |

Any other path returns `404 This URI does not exist` (✓ 1.2.28). `/api` with any other query string
returns `400 cannot parse` (✓ 1.2.28). The query string must be sent literally, commas included.

## 3. Live status: `GET /temp`

✓ 1.2.28 example:

```json
{"temp":85.17,"temp_set":85.00,"state":"S_Hold","pwm":20,"timestamp":168520263}
```

| Field | Meaning |
|---|---|
| `temp` | Water temperature, °C, two decimals. **A bare `nan`** (not valid JSON) when the kettle is off its base (✓ 1.2.28 shape; `-nan` also reported). Replace it before parsing. |
| `temp_set` | Target temperature, °C, never above the kettle's maximum: 100 °C minus 0.36 °C per 100 m of its altitude setting (✓ 1.2.28, see below) |
| `state` | Operating state, see [§7](#7-states). Mixed case, e.g. `S_Off`, `S_Hold` |
| `pwm` | Heater controller output: `-10` idle, up to about `110` at full power, about `20` while holding (✓ 1.2.28 for -10 and 20) |
| `timestamp` | Milliseconds since the kettle booted. A smaller value than last time means it restarted (✓ 1.2.28) |

The temperature is reported in °C regardless of the display units (✓ 1.2.28).

**The maximum.** The settings record keeps whatever target was written, but the kettle heats to
`temp_set`, which it caps at the boiling point for its altitude setting. With 100 °C written
(✓ 1.2.28):

| Altitude setting | 0 m | 120 m | 420 m | 1500 m | 3000 m |
|---|---|---|---|---|---|
| `temp_set` | 100.00 | 99.57 | 98.49 | 94.60 | 89.20 |

The sensor can read low at the boil, so `temp` may never get there: at 120 m it levelled off at
97.8 °C while the water boiled, and the state stayed `S_Heat` for the 40 s or so until the target was
lowered (✓ 1.2.28). Whether the firmware would end that by itself is unknown.

## 4. Settings record: `GET` / `POST /api`

`GET /api?i=0,p=0,d=0,t=3,s=1` returns exactly 17 bytes (✓ 1.2.28). The same record is served over
Bluetooth as characteristic `2291c4b5` (1.2.26).

### 4.1 Layout

Bytes 0-1 are a little-endian **mask**. On a read it marks which fields are present and also carries
some values. On a write it selects which fields to change; the kettle keeps every field you don't
select (✓ 1.2.28).

| Bytes | Field | Mask bit | Encoding |
|---|---|---|---|
| 0-1 | mask | — | u16 LE, see 4.2. A full read shows `0x17F7` with units °C (✓ 1.2.28) |
| 2-3 | altitude | `0x0001` | u16 LE. Bit 15 set: metres in the low 15 bits. Clear: feet. 0-3000 m, stored in 30 m steps |
| 4-5 | target temperature | `0x0002` | u16 LE temperature, see 4.3 |
| 6-7 | schedule temperature | `0x0004` | u16 LE temperature. The factory value is `0x80C0` (96 °C) |
| 8 | schedule minute | `0x0004` | 0-59 |
| 9 | schedule hour | `0x0004` | 0-23 |
| 10 | clock minute | `0x0010` | 0-59. Seconds are kept by the kettle |
| 11 | clock hour | `0x0010` | 0-23, the kettle's local time |
| 12 | clock display | `0x0020` | 0 off, 1 digital, 2 analog |
| 13 | hold minutes | `0x0040` | 0, 15, 30, 45 or 60 |
| 14 | chime volume | `0x0080` | 0 (off) to 10 |
| 15 | language | `0x1000` | 0 English, 1 French, 2 Spanish, 3 Chinese (Simplified), 4 Chinese (Traditional); 5 and 6 exist but are unconfirmed |
| 16 | revision | — | Counter bumped on every change (✓ 1.2.28: 0 → 1 → 2 across two writes) |

### 4.2 Mask bits that carry values

| Bit | Meaning |
|---|---|
| `0x0008` | Schedule enabled (value) |
| `0x0100` | Units field present (selector) |
| `0x0200` | Units are °C when set, °F when clear (value) |
| `0x0400` | Pre-boil field present (selector) |
| `0x0800` | Pre-boil on (value) |

A valid read always has `0x0002` and `0x0100` set; reject records without them.

### 4.3 Temperature encoding

The kettle uses two encodings in the same field (✓ 1.2.28 for both):

- **Bit 15 set:** half-degrees Celsius. `0x80C8` = 200 / 2 = **100.0 °C**.
- **Bit 15 clear:** whole degrees Fahrenheit. `0x00B9` = **185 °F** = 85.0 °C.

A target set from the dial or the console is stored in °F even when the display shows °C
(✓ 1.2.28). Writes may use either encoding; half-degrees Celsius is the precise one.

### 4.4 Worked example (✓ 1.2.28)

```
f7 17 a4 81 b9 00 c0 80 00 00 3a 05 00 0f 05 00 00
```

| Bytes | Value |
|---|---|
| `f7 17` | mask `0x17F7`: all fields present, °C, schedule off, pre-boil off |
| `a4 81` | `0x81A4`: bit 15 set, 420 m |
| `b9 00` | target 185 °F = 85.0 °C |
| `c0 80` | schedule temperature 96.0 °C |
| `00 00` | schedule 00:00 |
| `3a 05` | clock 05:58 |
| `00` | clock display off |
| `0f` | hold 15 min |
| `05` | chime 5 |
| `00` | English |
| `00` | revision 0 |

### 4.5 Writing

POST the 17-byte record to the same URL with only the selector bits of the fields you are changing,
and zeros elsewhere. The kettle answers `OK` (✓ 1.2.28). Examples:

| Change | Record (hex) |
|---|---|
| Chime volume 4 | `8000` + 12 × `00` + `04` + `0000` |
| Target 85 °C | `0200` `0000` `aa80` + 11 × `00` |
| Units °C | `0003` + 15 × `00` |
| Units °F | `0001` + 15 × `00` |
| Pre-boil on | `000c` + 15 × `00` |
| Altitude 420 m | `0100` `a481` + 13 × `00` |
| Clock 07:59 | `1000` + 8 × `00` + `3b` `07` + 5 × `00` |

**Always read the record back** after writing, every second for up to about 8 seconds, until the
field shows the new value. Do not re-send a write that wasn't confirmed: read the state and decide.
When checking a clock write, accept the next minute too.

Writing the schedule fields (`0x0004`) sets time and temperature but does not enable the schedule
(1.2.26). Enabling is done through the console (`setsetting schedon`), and once/daily cannot be told
apart on read-back (1.2.26). This library offers disabling only; see [SAFETY.md](SAFETY.md).

## 5. Console: `GET /cli`

`GET /cli?cmd=<command>` runs a console command. Words are joined with `+`, for example
`/cli?cmd=ss+S_Heat`.

**On 1.2.26 and newer the console prints nothing back** (✓ 1.2.28): every request returns the same
HTML form. Commands still run. Confirm their effect by reading `/temp` or `/api`.

Commands this library uses (✓ 1.2.28):

| Command | Effect |
|---|---|
| `ss S_Heat` | Start heating to the current target (`ss` is short for `setstate`) |
| `ss S_Off` | Stop heating |
| `setsetting schedon 0` | Disable the schedule (1.2.26) |

Other commands known to be safe (1.2.26 / 1.1.x, not used by this library):
`setsettingd settempr <°F>` (target, whole °F; ✓ 1.2.28), `setunitsc`, `setunitsf`, `setclock <h> <m> [s]`,
`setaltitudem <m>`, `setdigital`, `setanalog`, `1` / `2` (short-press buttons), `q` / `w` (turn the dial),
`buz <freq> <duty> <ms>` (beep).

**Commands that must not be sent.** These drive hardware directly or change configuration and
firmware, bypassing the kettle's own safety logic: `heaton`, `heatoff`, `warmon`, `warmoff`, `warmduty`,
`gpioset`, `set_period`, `max_duty`, `min_duty`, `reset`, `clrsettings`, `wifierase`, `wifioff`,
`provreset`, `wifista*`, `wifisap*`, `setpart`, `eraseotherpart`, `httpfw`, `httpdwn`, `bledis`,
`adcsamples`. This library refuses all of them, and anything else not on its allowlist.

The full command list printed by `help` on older firmware is in
[research/bramboe.md](research/bramboe.md) and [research/ble-and-staggassistant.md](research/ble-and-staggassistant.md).

## 6. Firmware page: `GET /`

HTML with the running firmware and the flash partitions (✓ 1.2.28):

```
EKG
Current version: 1.2.28 CLI
Build time: 21:40:30
Build date: Nov 12 2026
Boot partition: ota_0
Running partition: ota_0
partition 'factory' at 0x10000 size 0x200000 encr 0 state ?? fw version 1.1.14SSB
partition 'ota_0' at 0x210000 size 0x200000 encr 0 state valid fw version 1.2.28
partition 'ota_1' at 0x410000 size 0x200000 encr 0 state valid fw version 1.2.26
```

The kettle updates itself over Wi-Fi: this one moved from 1.2.26 to 1.2.28 in November 2026 without
user action, and keeps the previous version in the other partition (✓ 1.2.28).

## 7. States

| `state` | Meaning |
|---|---|
| `S_Off` | Off (✓ 1.2.28) |
| `S_Standby` | Standby (1.2.26) |
| `S_Heat` | Heating to the target (✓ 1.2.28) |
| `S_StartupToTempr` | Heating after power-up (1.2.26) |
| `S_PreBoil` | Pre-boil phase: boiling before cooling to the target (1.2.26) |
| `S_Hold` | At temperature, holding for the hold time (✓ 1.2.28) |
| `S_NoWater` | Dry-boil protection tripped: the kettle refuses to heat (1.2.26) |
| `S_FAIL` | Fault (1.2.26) |
| `S_OTA` | Firmware update in progress (1.2.26) |

After reaching the target the kettle enters `S_Hold` for the hold time, then `S_Off`; with hold 0 it
goes straight to `S_Off` (✓ 1.2.28 for the 15-minute hold). Lifting the kettle switches it off.

## 8. Firmware generations

| Firmware | Status | Settings | Console output |
|---|---|---|---|
| 1.1.x (e.g. 1.1.76SSP) | `/cli?cmd=state` text | `/cli?cmd=prtsettings` text | yes |
| 1.2.24 | local readings silenced | — | no |
| 1.2.26 | `/temp` JSON | `/api` record | no |
| **1.2.28** | `/temp` JSON (✓) | `/api` record (✓) | no (✓) |

This library requires 1.2.26 or newer and has been tested on 1.2.28.

## 9. Bluetooth

Outline only: this library does not use Bluetooth yet. From 1.2.26 reports, not verified on 1.2.28.

- **Operational service** `7aebf330-6cb1-46e4-b23b-7cc2262c605e`, visible only after connecting. No
  pairing or unlock step is reported. One connection at a time.
- **Characteristics** `2291c4bX-5d7f-4477-a88b-b266edb97142`:

| X | Properties | Meaning |
|---|---|---|
| 1 | notify | 16-byte status: sequence (bytes 4-5), state code (6), temperature `raw/10 - 50` °C in bytes 12-13 (0 = lifted), target (14) |
| 4 | read, write | Read: IPv4 + SSID. Write: `<HHI` config records; `(3, 1, 500)` sets the status notify interval to 500 ms. Other record types affect Wi-Fi and the heater directly: do not write them |
| 5 | read, write, notify | The 17-byte settings record from [§4](#4-settings-record-get--post-api) |
| 6 | write, notify | Text console (commands end in `\n`); silent on 1.2.26 |
| 7 | read | Firmware string, e.g. `1.2.26 C` |
| 8 | read | Device name `EKG-xx-xx-xx` |
| 9 | read | A MAC address as text (sources disagree whether Wi-Fi or Bluetooth) |

- **State codes in characteristic 1:** 0 off, 1 heating after power-up, 5 heating, 7 hold, 8 no water;
  others unknown.
- **Starting and stopping heating over Bluetooth is unreliable.** Sources disagree: one toggles power
  with console command `2` (the button) under strict state checks; others found no safe way.
- **Wi-Fi provisioning** uses the standard ESP-IDF provisioning service (`021a9004-…`), security 1.

The Bluetooth sources disagree in places; see [research/](research/).

## 10. What the kettle cannot tell you

- **Water level.** There is no level sensor. An empty kettle is detected only once heating starts:
  the firmware trips `S_NoWater`, and the temperature rises far faster than with water in it. See
  [SAFETY.md](SAFETY.md).
- **Model.** Nothing in the protocol names the model (Stagg EKG Pro, Corvo EKG Pro, Studio Edition).
  The firmware identifies itself only as the `ekg-firmware` project.
- **Who changed what.** Changes from the dial, the Fellow app and this protocol look the same.

## 11. Open questions

- Does any console command still produce output on 1.2.28 through another channel?
- What do language values 5 and 6 mean?
- Which suffixes (`SSP`, `SSB`) in old firmware names identify which hardware variant?
- Do the Corvo EKG Pro and Studio Editions run identical firmware? Reports welcome:
  see [COMPATIBILITY.md](COMPATIBILITY.md).
