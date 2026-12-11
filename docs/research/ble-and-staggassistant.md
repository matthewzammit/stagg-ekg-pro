# Fellow Stagg EKG Pro: BLE protocol and staggassistant (Wi-Fi) reference

Research date: 2026-12-11. Reading only: no kettle or other LAN device was contacted.

## Sources

| Tag | Source | Revision read |
|---|---|---|
| **[BLE]** | github.com/cermakjn/ha-fellow-stagg-ekg-pro (MIT), `custom_components/fellow_stagg_ekg_pro/*` + README | HEAD `37dc9a6e` (2026-01-20) |
| **[LIB]** | codeberg.org/breiflabb/ekg-pro-ble-lib (upstream of [BLE]), `kettle_ble.py`, `const.py`, `readme.md` | HEAD `347b6f34` (2025-11-05) |
| **[SA]** | github.com/fabiankirchen/staggassistant (MIT), `custom_components/staggassistant/*.py`, `tests/*.py`, README | HEAD `4623e463` (2026-11-22), manifest version `0.4.0-beta.2` |
| **[FORUM]** | community.home-assistant.io/t/863026 (Discourse JSON API; 25 posts, #1 to #26, #15 deleted; there is no page 2) | fetched 2026-12-11 |
| **[TT]** | Firmware static analysis wiki by tomtastic, credited in the [SA] README: `github.com/tomtastic/homebridge-stagg-ekg-pro/wiki` pages `1.1.76SSP` and `1.2.26` (git clone of the `.wiki` repo) | fetched 2026-12-11 |
| **[WM]** | github.com/Willmac16/homebridge-kettle, branch `ekg-pro-cli` (linked from [FORUM] #23): `tools/kettle.sh`, `lib/stagg-ekg-pro-client.js`, `test/parsers.test.js` | fetched 2026-12-11 |

Not reachable: `https://sharetext.io/9fa1ac60` (the paste in [FORUM] #22) returns "404 · Not found ... may have expired or been deleted". `github.com/tomtastic/stagg-ekg-pro` (linked in [FORUM] #23 and the [SA] README) returns 404 on the GitHub API.

[TT] is not one of the three requested sources. I included it because [SA] credits it and because it is the only source with characteristic properties, a live GATT capture, and firmware-level byte semantics. Each claim below is tagged with its source. [TT] is static analysis of firmware images 1.1.76SSP and 1.2.26 plus a read-only live capture on 1.1.76SSP. None of the sources covers firmware 1.2.28.

---

## A. BLE protocol

### A.1 Advertisement and identity

- **Name format:** `EKG-%02x-%02x-%02x`, the last three octets of the kettle MAC ([TT] 1.2.26 "Wi-Fi provisioning and PoP", DROM `0x575c`). [SA] matches it with `^EKG-([0-9a-f]{2})-([0-9a-f]{2})-([0-9a-f]{2})$`, case-insensitive (`kettle_discovery.py:45-47`). [SA] and [TT] both say the suffix equals the last three **Wi-Fi** MAC octets ([SA] `kettle_discovery.py:3-5`; [TT] 1.1.76 "Live identity" table, confirmed by the owner on a live device).
  - A kettle named `EKG-xx-yy-zz` therefore most likely has a Wi-Fi MAC ending `xx:yy:zz` (inference, not verified).
- **Advertised service UUID:** `021a9004-0382-4aea-bff4-6b3f1c5adfb4`. This is what your kettle shows. [TT] identifies it as the **legacy ESP-IDF protocomm Wi-Fi provisioning** service, not the operational kettle protocol ([TT] 1.1.76 "Operational GATT service"). The operational service `7aebf330-6cb1-46e4-b23b-7cc2262c605e` is found only after connecting ([TT] live capture).
- **[SA] service UUIDs it treats as "kettle-shaped"** (`kettle_discovery.py:53-57`): `7aebf330-6cb1-46e4-b23b-7cc2262c605e`, `2291c4b5-5d7f-4477-a88b-b266edb97142`, `021a9004-0382-4aea-bff4-6b3f1c5adfb4`. [SA] `manifest.json:5-8` matches `{"local_name": "EKG-*"}` or `{"service_uuid": "2291c4b5-…"}`.
- **[BLE] matcher:** `manifest.json:4-8` uses only `service_uuid: 2291c4b5-5d7f-4477-a88b-b266edb97142`, and `config_flow.py:76` filters discovered devices by the same UUID. `2291c4b5` is a **characteristic** UUID, so a kettle advertising like yours (`021a9004` only) probably will not trigger [BLE] auto-discovery. The flow then falls back to manual MAC entry (`config_flow.py:79-80`). This is my inference and has not been tested.
- **Single central:** the [BLE] README says (line 295) "Make sure the kettle isn't connected to another device (e.g., Fellow app)". The legacy `/cli state` output includes a `ble conn=0` line ([WM] `test/parsers.test.js:26`).

### A.2 GATT table

All nine operational characteristics use the base `2291c4bX-5d7f-4477-a88b-b266edb97142` under service `7aebf330-6cb1-46e4-b23b-7cc2262c605e`. The table merges [TT] 1.1.76 "Operational GATT findings" (static flags, live properties and live reads on 1.1.76SSP) with the names [SA] uses (`const.py:19-23`). [TT] says the UUID set is byte-identical in 1.2.26, but roles were "**not** re-verified on a live v1.2.26 device".

| UUID (short) | Properties (live, 1.1.76) | Size | Meaning | Used by |
|---|---|---|---|---|
| `c4b1` | read, notify | 16 | Saved 16-byte record. Read all zeros in the capture. Status only, no write path | none |
| `c4b2` | read, notify | n/a | Registered but no dispatcher case. Read returns ATT error `0x0e` | none |
| `c4b3` | read, notify | n/a | Same as `c4b2` | none |
| `c4b4` | read, write | read 39 / write 8 | Read: 39-byte status record (IPv4, counter, SSID, flag). Write: exactly 8 bytes, the `RT_Params` structure (A.5) | [SA] reads it as `BLE_STATUS_UUID` |
| `c4b5` | read, write, notify | 17 | **Settings record `RT_Settings`** (A.3). Same builder and parser as HTTP `/api?t=3` | [BLE]/[LIB] `MAIN_CONFIG_UUID` (`const.py:4`) |
| `c4b6` | write, notify (not readable) | n/a | Write branch rejects. No usable path found | none |
| `c4b7` | read, write | 32 | Firmware version string (e.g. `1.1.76SSP C` + padding). Writes of 2–1024 bytes are copied to a buffer whose consumer is unresolved | [SA] `BLE_FIRMWARE_UUID` |
| `c4b8` | read | 12 | Advertised name, e.g. `EKG-2d-10-f0` | [SA] `BLE_NAME_UUID` |
| `c4b9` | read | 18 | MAC string, NUL-terminated, e.g. `24:DC:C3:2C:10:F0\0` | [SA] `BLE_IDENTITY_UUID`, which it stores as `wifi_mac` (but see C.1) |

Live 1.1.76SSP read values ([TT] "Read-only baseline capture"):

```
c4b1 (16) 00000000000000000000000000000000
c4b4 (39) c0a808c471006c61623132362d6b32000000000000000000000000000000000000000000000006
c4b5 (17) f7170080c600c08000003309010f060004
c4b7 (32) 312e312e373653535020430000000000ffff3fb3000000000000000000000000
c4b8 (12) 454b472d32642d31302d6630                       ("EKG-2d-10-f0")
c4b9 (18) 32343a44433a43333a32433a31303a463000           ("24:DC:C3:2C:10:F0\0")
```

Other BLE services ([TT]):
- Legacy provisioning `021a9004-…`, characteristics `021aff50` `prov-scan`, `021aff51` `prov-session`, `021aff52` `prov-config`, `021aff53` `proto-ver`, `021aff54` `prov_cst` (writes the Wi-Fi STA password field). None of them reaches the kettle controller.
- Protocomm `1775244d-6b43-439b-877c-060f2d9bed07`, endpoints `1775ff50` to `1775ff53`. It is present when Wi-Fi provisioning is active.

### A.3 `c4b5` 17-byte settings record (read, write, notify)

**Library view** ([LIB] `kettle_ble.py:52-72`, copied into [BLE] `kettle_ble.py:5-24`; [BLE] README lines 265-284):

| Byte | [LIB]/[BLE] meaning | Encoding |
|---|---|---|
| 0 | Status flags. `0x08` = schedule enabled | bit |
| 1 | Control flags. `0x02` = Celsius (0 = °F), `0x08` = pre-boil on | bits. The enum `Units.CELSIUS = 0x17`, `FAHRENHEIT = 0x15` ([LIB] `:26-29`, [BLE] `:48-51`) is the whole byte |
| 2–3 | Altitude in metres | decode `((b3 & 0x7F) << 8) | b2`, rounded to 30 m. Encode `b2 = m & 0xFF`, `b3 = 0x80 + ((m >> 8) & 0x7F)`, with m clamped to 0–3000 and quantised to 30 m ([BLE] `:211-214`, `:588-592`) |
| 4 | Target temperature | value / 2 = °C, so writes use `int(C*2)`, clamped 0–100 °C ([BLE] `:195`, `:377-387`). Always stored in °C. F is converted in software |
| 5 | "Unknown/status" | (none) |
| 6 | Schedule target temperature | value / 2 = °C. `0xC0` means "disabled" (sentinel) |
| 7 | "Unknown/status" | (none) |
| 8 | Schedule minute 0–59 | (none) |
| 9 | Schedule hour 0–23 | (none) |
| 10 | Clock minute | (none) |
| 11 | Clock hour | (none) |
| 12 | Clock mode | 0 = off, 1 = digital, 2 = analog |
| 13 | Hold minutes | 0 = off. [LIB] says the kettle supports 0/15/30/45/60 ([LIB] `:437-438`). [BLE] clamps to 0–60 |
| 14 | Chime volume | 0 = off, 1–10 |
| 15 | Language | 0 English, 1 French, 2 Spanish, 3 Simplified Chinese, 4 Traditional Chinese. Korean and Japanese are unknown (`#KOREAN = ?` [LIB] `:44-45`) |
| 16 | Counter, incremented on every write. [LIB] says bit 3 (`0x08`) = schedule mode (1 = ONCE, 0 = DAILY), "can only enable once through BLE" ([LIB] `:71-72`) | `(counter + 1) & 0xFF` |

**Firmware view** ([TT] 1.1.76 "`t=3`: 17-byte RT_Settings", same parser as BLE `c4b5`). All multi-byte fields are little-endian:

| Offset | Size | Meaning |
|---|---|---|
| 0x00 | 2 | **Change/presence mask with embedded boolean values** (u16 LE) |
| 0x02 | 2 | Altitude, raw 16-bit setting |
| 0x04 | 2 | Target temperature, raw 16-bit encoding "including its unit/format flag" |
| 0x06 | 2 | Scheduled target temperature, same raw encoding |
| 0x08 | 2 | Schedule time (minute, hour) |
| 0x0A | 2 | Clock time (minute, hour) |
| 0x0C | 1 | Clock mode 0/1/2 |
| 0x0D | 1 | Hold minutes |
| 0x0E | 1 | Chime volume |
| 0x0F | 1 | Language ID |
| 0x10 | 1 | Settings ordinal/counter |

Mask bits (u16 at offset 0). On a write the firmware applies **only** the fields whose "apply" bit is set:

| Bit | Meaning |
|---|---|
| `0x0001` | apply altitude |
| `0x0002` | apply target temperature |
| `0x0004` / `0x0008` | apply schedule-enabled / schedule-enabled **value** |
| `0x0010` | apply clock time |
| `0x0020` | apply clock mode |
| `0x0040` | apply hold time |
| `0x0080` | apply chime |
| `0x0100` / `0x0200` | apply units / **Celsius value** |
| `0x0400` / `0x0800` | apply pre-boil / pre-boil **value** |
| `0x1000` | apply language |

- A read (GET) returns mask `0x15F7` OR the current value bits ([TT]). This explains the library's "byte 1 = 0x17 Celsius / 0x15 Fahrenheit": `0x15` is the high byte of `0x15F7`, and `+0x02` is the Celsius value bit `0x0200`.
- **There is no write branch for offsets 0x06 (schedule temperature) or 0x08 (schedule time).** A write can only toggle schedule-enabled ([TT]).
- [TT] says the parser does not confirm that byte 16 bit 3 has a schedule-mode role.

**Decoded live sample** `f7 17 00 80 c6 00 c0 80 00 00 33 09 01 0f 06 00 04` ([TT] capture, decoded by me):

| Field | Raw | Value |
|---|---|---|
| mask | `0x17F7` | `0x15F7` plus `0x0200` (Celsius). Schedule value bit `0x0008` = 0 (off). Pre-boil value bit `0x0800` = 0 (off) |
| altitude | `0x8000` | 0 m. Bit 15 is set |
| target | `0x00C6` | 198, i.e. 99.0 °C under the `/2` rule |
| schedule temperature | `0x80C0` | byte 6 = `0xC0`, the library's "disabled" sentinel. Byte 7 = `0x80` |
| schedule time | `00 00` | 00:00 |
| clock | `33 09` | 09:51 |
| clock mode | `01` | digital |
| hold | `0x0F` | 15 min |
| chime | `06` | 6 |
| language | `00` | English |
| counter | `04` | 4 |

**Write procedure used by [BLE]/[LIB]:**
1. Read the 17 bytes (`read_gatt_char`; [BLE] `:136-144`).
2. Modify the bytes for the setting being changed.
3. Set `byte16 = (last_counter + 1) & 0xFF` ([BLE] `:157`, [LIB] `:229`).
4. Write all 17 bytes (`write_gatt_char`, default write type; [BLE] `:160`).

[BLE] also differs from [LIB] in three ways:
- It **always overwrites bytes 10/11 with the host's current HH:MM** on every write ("Automatic clock sync on every BLE request", [BLE] `:151-154`, README line 13).
- It applies a 200 ms debounce ([BLE] `:116-121`).
- It uses a 20 s timeout and `bleak-retry-connector` with 3 attempts ([BLE] `:87`, `:99-104`).

Because the read-back mask is `0x15F7`, writing back what was read re-applies every writable field ([TT] mask semantics, my inference). Per [TT], a minimal write could set only the one apply bit you need, e.g. `0x0002` for target temperature. Nobody in these sources has tested that.

**Schedule writes** ([BLE] `:618-688`, [LIB] `:522-588`):
- **OFF:** clear `byte0 & 0x08`, set byte 6 = `0xC0`, bytes 8 and 9 = 0.
- **ONCE/DAILY:**
  1. If a schedule is already enabled ([BLE]), or enabled in a different mode ([LIB]), first write a disable record and sleep 0.3 s.
  2. Then set `byte0 |= 0x08`, byte 6 = `int(C*2)`, byte 8 = minute, byte 9 = hour, and set or clear `byte16 bit 0x08`.
- **Bug in both:** `_write_state` then replaces byte 16 with `counter + 1`, so the once/daily bit is lost ([BLE] `:670-676` vs `:157`; [LIB] `:583-585` vs `:229`; also reported in [TT] "Library limitations").
- [TT] also says the firmware ignores bytes 6 and 8–9 on write, so schedule time and temperature over BLE are unconfirmed.

### A.4 `c4b4` 39-byte status record (read)

[SA] `parse_status_record` (`kettle_discovery.py:189-213`; docstring says "observed on firmware 1.1.7x/1.2.26"):

| Bytes | Meaning |
|---|---|
| 0–3 | IPv4 address, network byte order. `0.0.0.0` / `255.255.255.255` means not connected |
| 4–5 | Status counter, parsed **big-endian** |
| 6–37 | SSID / status payload, NUL-padded (32 bytes) |
| 38 | Status flag |

- Live example ([TT]): `c0a808c4` = 192.168.8.196, `7100`, SSID `lab126-k2`, flag `0x06`.
- [SA] unit test fixture (`tests/test_discovery.py:39-49`) is synthetic: `c000020a` 7100 "TestNetwork" … `22`, parsed as ip 192.0.2.10, counter 0x7100, status 0x22.
- [TT]'s `/api t=4` table labels offset 0 as a "status timestamp/sequence word" and the 32-byte block as opaque. The live data shows offset 0 is the IP (see C.4).
- **No current water temperature, heating state, on-base or water-level field** has been identified in `c4b4` or `c4b5` by any source.

### A.5 `c4b4` 8-byte write: `RT_Params` ([TT] only; no library implements it)

```c
struct RT_Params { int16_t type; int16_t ordinal; int32_t value; };  // little-endian, exactly 8 bytes on BLE
```

- **Ordinal rule:** a record is accepted only if its signed `ordinal` is strictly greater than the last accepted one. Lower or equal ordinals are ignored silently.
- Type 0 with a changed value resets ordinal tracking.
- BLE and HTTP `/api?t=5` share the same parser singleton, so they share ordinal state.

| type | Effect |
|---|---|
| 0 | Session/ordinal sync |
| 1 | Set target temperature (raw 16-bit encoding) |
| 2 | Add signed `value` to the current target, in active units |
| 3 / 4 / 5 | Notification interval for record type 3 / 4 / 5. Type 4 is the same setting as CLI `tstprd` |
| 6 | **Raw GPIO 25 (triac/"WARM") duty**: `<=0` low, `1..99` timed duty, `>=100` high. **Bypasses the kettle state machine.** [TT] marks it as quarantined (unsafe) |
| 7 | Posts `value` to the `EKG_EVENTS` Wi-Fi/provisioning loop: 0 WiFiStop, 1 StartSoftAP, 2 StartSta, 3 **EraseAll**, 4 EraseStaOnly, 5 ProvStart, 6 ProvStop, 7 WiFiOn. Not a heat event |

### A.6 What can be read and written over BLE

| Capability | Status | Source |
|---|---|---|
| Read target temperature, units, hold minutes, pre-boil, chime, clock and clock mode, altitude, language, schedule-enabled (+ time and temperature as stored) | Yes, `c4b5` | [LIB]/[BLE]/[TT] |
| Read **current water temperature** | **Not found.** [BLE] README line 33: "No real-time current temperature during heating". `water_heater.current_temperature` returns the target ([BLE] `water_heater.py:54-59`). [FORUM] #2 (Murp) claims "able to read the temperature" but gives no detail. Firmware has a string `ble_send_tempr` ([TT] 1.1.76 "Device States"), but no characteristic is tied to it | conflicting, see C |
| Read heating state (`S_Heat`/`S_Hold`/off), on-base, water level | **Not found** over BLE | none |
| Read IP, SSID, firmware version, name, MAC | Yes (`c4b4`, `c4b7`, `c4b8`, `c4b9`) | [SA]/[TT] |
| Write target temperature, units, hold, pre-boil, chime, clock and mode, altitude, language, schedule on/off | Yes, `c4b5` | [LIB]/[BLE]/[TT] |
| Write schedule time and temperature | Libraries do it. Firmware parser reportedly ignores it | [LIB] vs [TT] |
| Turn heating **on/off** (state-machine `S_Heat`/`S_Off`) | **Not possible** per [BLE] README line 31 ("Cannot turn on the kettle remotely"), [LIB] readme ("real-time controls … yet to be discovered"), and [TT] (no BLE path reaches the controller, "proposed c4b4 heat event IDs … disproved"). Only the raw triac-duty path (`RT_Params` type 6) exists, and it is unsafe | [BLE]/[LIB]/[TT] |
| `async_set_power` | [BLE] `kettle_ble.py:322-361` "power" only sets hold to 30 or 0. It is **not wired to any entity** | [BLE] |
| Workaround on | [FORUM] #7, #12: write a schedule for now + 1 min (with hold 30) and restore it later. This changes the kettle clock | [FORUM] |
| Workaround off | [FORUM] #7, #10: send the "reset" text command. It works but disconnects the kettle for a while. The transport for "text commands" over BLE is not stated (see C) | [FORUM] |

### A.7 Notifications

- `c4b5` notifies the full 17-byte record. [LIB] `:125-152` and [BLE] `:123-134` say it fires **only when settings change via the kettle menu** (clock, chime, target temperature), "not during heating or temperature changes".
- `c4b1`, `c4b2`, `c4b3` advertise notify ([TT]). No payload is documented.
- [BLE] subscribes on connect (`start_notify`, `:109-112`) and polls with a read every **5 s** while holding a persistent connection (`__init__.py:29`).

### A.8 Auth / pairing / security

- **Operational GATT:** the libraries do a plain connect with no pairing, bonding or unlock. [TT] says "the operational library performs no app-layer unlock".
- **Provisioning:** ESP-IDF Security 1 with the hardcoded proof-of-possession (PoP) `abcd1234`. This is not a pairing PIN.
- **BLE-related CLI commands** ([WM] help list `tools/kettle.sh:84-86`): `blesec` "start ble security", `bleen` "enable/start BLE", `bledis` "disable/stop BLE".
- 1.2.26 logs build flags `USE_BLE_SECURITY_MAX defined` / `USE_BLE_SECURITY_NORMAL defined` ([TT]).
- Whether 1.2.28 requires bonding: **not found.**
- [FORUM] #20 (breiflabb) and #21 speculate that a "magic unlocking sequence" like the EKG+ might exist. [TT] found no such route on 1.1.76 or 1.2.26.

### A.9 Known limitations (BLE)

1. No remote on/off. Schedule-based workaround only.
2. No live water temperature or heating state.
3. Clock sync has no seconds field, so the clock drifts ([BLE] README line 32).
4. Schedule mode bit is overwritten (bug above). Schedule time and temperature may be ignored by firmware.
5. Language enum is incomplete. [LIB] `get_language` ends with the source-level bug `return Non` (file truncated; [LIB] last line).
6. One BLE central at a time.

---

## B. staggassistant (Wi-Fi HTTP)

### B.1 Transport

- **Modern firmware (1.2.26+):** `GET http://<host>/temp` returns JSON. The firmware format string is `{"temp":%.2f,"temp_set":%.2f,"state":"%s","pwm":%d,"timestamp":%u}` ([TT] 1.2.26 "/temp"). This matches your 1.2.28 output exactly.
  - Accepted if it is a dict containing `temp` and (`temp_set` or `state`) ([SA] `api.py:405`).
  - `nan` / `-nan` / `+nan` are replaced with `null` before `json.loads` (`api.py:73-76`, `:214-222`). Floats outside −10…150 are treated as None (`api.py:199-211`).
  - **`pwm` and `timestamp` are ignored.**
  - [SA] also tries `clock`, `boil_temp` and `temprB` from `/temp` (`coordinator.py:534-536`). These are not in the firmware format string, so on real 1.2.26+ they are always absent: clock comes only from the optimistic cache, and boil temperature is computed as `round(100 - altitude_m/285, 1)` (`coordinator.py:605-610`).
- **Commands:** `GET http://<host>/cli?cmd=<tokens joined by '+'>`. There is no other URL encoding, and the host must pass `is_valid_host` ([SA] `api.py:286-295`). Example: `http://192.168.1.100/cli?cmd=ss+S_Heat` (`tests/test_firmware_v1226.py:253`).
- **Legacy (<1.2.26):** `GET /cli?cmd=state` returns text. Required regexes: `tempr(?![TB])=`, `temprT=`, `mode=` (`api.py:77-79`, `:307-313`). Real captured output ([WM] `test/parsers.test.js:7-28`, reused in [SA] `tests/test_parsing.py:8-29`):

  ```
  scrname=wnd
  value=50662426
  mode=S_Off
  tempr=50.491463 C        <- current water temperature
  temprB=99.459999 C       <- boil point
  temprT=96.111115 C       <- target
  ketl= ho 0 wd 0 nw 0 ipb 0 bf 0 tr 0
  temps=205 F
  tempsc=192 2C
  units=1
  clock=12:26
  ticks=991020 0 989274
  ble conn=0
  ```

  `ketl` flags parsed by [SA] (`coordinator.py:584-592`): `nw` no water, `tr` target reached, `ipb` in pre-boil, `ho` hold. `wd` and `bf` are not interpreted. Other real modes captured by [WM]: `S_Heat`, `S_Hold`, `S_Hold+menu`, `S_StartupToTempr`, `S_Calib_Started+menu` (`test/parsers.test.js:30-143`). When the kettle is lifted, `tempr=nan` ([SA] `tests/test_parsing.py:44-51`).
- **ESP32 protection:**
  - All requests are serialised by one `asyncio.Lock` with a 150 ms cooldown (`const.py:31`, `api.py:337-343`).
  - Timeouts: commands 10 s, `/temp` 6 s, state 6 s, whole poll 20 s.
  - `allow_redirects=False`. Response bodies are capped at 64 KiB.
  - Poll interval: default 15 s, range 5–120 s (`const.py:26-28`).

### B.2 Command allowlist and blocklist (exact)

`validate_command` (`api.py:252-283`) applies these checks in order:
1. Reject any `\n`, `\r`, `;`, `\x00`, or any char < 0x20 (this includes tab).
2. Reject empty commands.
3. Reject if **any token** (lower-cased) is in `BLOCKED_COMMANDS`, or the whole command is `ss`.
4. Require a full match against one `ALLOWED_COMMAND_PATTERNS` entry (`re.match` plus `\Z`).

**BLOCKED_COMMANDS** (`api.py:32-53`, 18 entries): `heaton`, `heatoff`, `warmon`, `warmoff`, `warmduty`, `gpioset`, `reset`, `clrsettings`, `wifierase`, `wifioff`, `provreset`, `eraseotherpart`, `adcsamples`, `htest`, `hperiod`, `triactrace`, `lpsleep`, `lpnow`.

**ALLOWED_COMMAND_PATTERNS** (`api.py:56-71`):

```
^ss (S_Heat|S_Off)\Z
^setsettingd settempr (?:1[0-9]{2}|20[0-9]|21[0-2])\Z         # °F integer 100–212
^setsetting hold ([0-9]|[1-5][0-9]|60)\Z                        # minutes 0–60
^setsetting boil [01]\Z                                          # pre-boil
^setsetting chime ([0-9]|10)\Z                                   # 0–10
^setsetting language [0-6]\Z
^setsetting clockmode [0-2]\Z
^setsetting schedon [01]\Z
^setsetting repeat_sched [01]\Z              (re.IGNORECASE; code sends "Repeat_sched")
^setsetting schtempr (?:1[0-9]{2}|20[0-9]|21[0-2])\Z           # °F integer 100–212
^setsetting schtime (?:[01]?[0-9]|2[0-3]):[0-5][0-9]\Z          # H:MM or HH:MM
^setaltitudem ([0-9]{1,3}|[12][0-9]{3}|3000)\Z                  # metres 0–3000
^setclock (?:[01]?[0-9]|2[0-3]) [0-5]?[0-9] [0-5]?[0-9]\Z      # h m s
^(setdigital|setanalog|setunitsc|setunitsf|1|2|q|w|2d|2u)\Z
```

Tests confirm these are explicitly rejected (`tests/test_safety.py:167-181`): `ss S_Hold`, `setsetting settempr 185` (it must be `setsettingd`), `setsettingd settempr 90`/`250`, `hold 61`, `chime 11`, `language 7`, `clockmode 3`, `setaltitudem 3001`, `schtime 25:00`, `setclock 25 0 0`. Injection attempts such as `ss S_Heat\nheaton`, `ss S_Off;wifierase` and tab-joined commands are also rejected (`tests/test_firmware_v1226.py:229-233`).

Full firmware CLI help list, for reference ([WM] `tools/kettle.sh:28-108`, from a kettle's `help` output). Entries marked † are in the [SA] blocklist:

`reset`†, `state`, `statesave`, `prtsaved`, `setstate`, `ss`, `shot`, `refresh`, `sleepms`, `setsetting <name> <int>`, `setsettingd <name> <double>`, `setsettings <name> <string>`, `setsettingb <name> <hex>`, `clrsettings`†, `prtsettings`/`prts`, `prtclock`, `setclock h m [s]`, `incclock`, `incticks`, `setanalog`, `setdigital`, `setaltitudem`, `setaltitudef`, `setunitsc`, `setunitsf`, `fwinfo`, `setpart`, `eraseotherpart`†, `heapprt`, `lvglinfo`, `lvglpon`, `lvglpoff`, `logprt`, `gpioset`†, `heaton`†, `heatoff`†, `warmon`†, `warmoff`†, `warmduty`†, `rmtflt`, `pwmprt`, `temp`, `tstprd`, `buz`, `wifiprt`, `wifierase`†, `wifisappw`, `wifistapw`, `wifistassid`, `wifioff`†, `wifion`, `wifisap`, `wifista`, `provreset`†, `mdns`, `blesec`, `bleen`, `bledis`, `iot`, `httpdwn`, `httpfw`, `httptest`, `1`, `1d`, `1u`, `2`, `2d`, `2u`, `q`, `w`, `left`, `right`, `bc`, `read_adc`, `temp_offset`, `adcsamples`†, `set_period`, `max_duty`, `min_duty`, `help`.

That list came from a pre-1.2.26 kettle (it has `iot`). [TT] says 1.2.26 has 89 table entries, adds `set_calib_params`, `set_fast_rise_params`, `set_plateau_params`, `triactrace`†, `lpsleep`†, `lpclock`, `rtcdrift`, `lpdiag`, `lpnow`†, `lpwhy`, and removes `iot`. `help`, `version`, `factory` and `settempr` resolve outside the table. New 1.2.26 HTTP actuator endpoints: `/htest?pwm=<0-100>&target=<C>`, `/htest?off=1`, `/hperiod?sec=<2|4|8>`. [SA] never calls them and blocks the same-named CLI tokens.

### B.3 Commands [SA] actually sends

| Function | Command(s) | File:line |
|---|---|---|
| Heat on | `ss S_Heat` (refused if `coordinator.data is None`, `is_docked == False`, `no_water`, or `mode == "S_NoWater"`) | `climate.py:119-144` |
| Heat off | `ss S_Off` | `climate.py:121-122` |
| Set target | `setsettingd settempr <round(C*1.8+32)>` with C clamped 40–100. Re-sends `ss S_Heat` only if already in HEAT and the interlocks pass | `climate.py:146-174` |
| Hold | `setsetting hold <0-60>` | `number.py:40-51` |
| Altitude | `setaltitudem <0-3000>` | `number.py:52-64` |
| Chime | `setsetting chime <0-10>` | `number.py:65-74` |
| Schedule temperature | `setsetting schtempr <round(C*1.8+32)>` with C 40–100 in 0.5 steps | `number.py:75-86` |
| Pre-boil | `setsetting boil 1` / `0` | `switch.py:33-34` |
| Clock style | off: `setsetting clockmode 0`; digital: `setdigital`; analog: `setanalog` | `select.py:26-30` |
| Language | `setsetting language <idx>`, idx 0..6 = `en, fr, es, zh-hans, zh-hant, ko, ja` | `select.py:32-35`, `:65-72` |
| Units | `setunitsc` / `setunitsf` | `select.py:37-40` |
| Schedule mode | off: `setsetting schedon 0`. once: `setsetting schedon 1` then `setsetting Repeat_sched 0`. repeat: `setsetting schedon 1` then `setsetting Repeat_sched 1` | `select.py:42-46` |
| Schedule time | Allowlisted (`setsetting schtime HH:MM`), but **no entity sends it** (no `schtime` in `number.py`, `select.py`, `switch.py` or `button.py`) | `api.py:67` |
| Sync clock | `setclock <h> <m> <s>` from HA local time | `button.py:120-124` |
| Buttons | `1` (menu/back press), `2` (dial press), `q` (rotate left), `w` (rotate right). Start brew timer = `2d`, sleep 2 s, then `asyncio.shield("2u")` | `button.py:102-124` |

[WM] uses `setstate S_Heat` (long form of `ss`) and `setsetting settempr <F>`, i.e. integer, not `setsettingd` ([WM] `index.js:91-115`, `tools/kettle.sh:21-24`).

### B.4 `prtsettings` parsing (legacy only)

- **Request:** `GET /cli?cmd=prtsettings` (`api.py:470-500`).
- **Recognised as real settings** if the text contains `st:` or matches `\bhold\s*[:=]`. If `/temp` worked and `prtsettings` returned HTTP 200 with no settings text, [SA] sets `prtsettings_supported = False` and stops asking (`api.py:492-500`).
- **Generic value regex:** `\b<name>\s*[:=]\s*([a-zA-Z0-9_.-]+)`, case-insensitive. Values containing `.` become float, else int, else string (`coordinator.py:371-385`).
- **Time regex:** `\b<name>\s*=\s*([0-9]+:[0-9]+)` (`:387-393`).
- **Schedule temperature regexes:** `schtempr\s*=\s*[^(\n]*\(\s*(-?[0-9.]+)\s*C\s*\)` (°C in parentheses), falling back to `schtempr\s*=\s*(-?[0-9.]+)\s*F`, which is converted with (F−32)/1.8 (`coordinator.py:73-74`, `:395-406`).

Settings fixture (`tests/test_parsing.py:53-65`, `tests/test_lifecycle_and_diagnostics.py:43-53`). It looks hand-written; no test is labelled as a real capture, so the actual `prtsettings` line format is **not confirmed** by any source:

```
st: hold = 45
st: boil = 1
st: chime = 7
st: altitude = 420
st: language = 2
st: units = 1
st: clockmode = 1
st: schedon = 1
st: Repeat_sched = 1
st: schtime = 07:15
st: schtempr = 185 F (85 C)
```

| Setting name | Unit / meaning | Range (allowlist or parser) | Read key → HA field |
|---|---|---|---|
| `settempr` | target, **°F**. Written via `setsettingd` | 100–212 (HA clamps to 40–100 °C, i.e. 104–212) | not read from prtsettings. Target comes from `temprT` or `temp_set` |
| `hold` | minutes. 0 = hold off | 0–60 | `hold_time_minutes`, `hold_enabled = hold > 0` |
| `boil` | pre-boil 0/1 | 0/1 | `pre_boil_enabled` |
| `chime` | volume. 0 = off | 0–10 | `chime_volume`, `chime_enabled` |
| `altitude` | metres (per `setaltitudem`). [TT] calls it a "raw 16-bit setting" | 0–3000 | `altitude_meters` |
| `language` | index | 0–6 | `language` |
| `units` | 1 = °C, else °F | 0/1 | `units` "C"/"F" |
| `clockmode` | 0 off, 1 digital, 2 analog | 0–2 | `clock_mode` |
| `schedon` | schedule enabled | 0/1 | `schedule_enabled`. Mode: 0 gives "off" |
| `Repeat_sched` | 1 = repeat daily, 0 = once | 0/1 | `schedule_mode` "repeat"/"once" |
| `schtime` | `H:MM` 24 h | 0:00–23:59 | `schedule_time` |
| `schtempr` | schedule temperature, °F (displayed as `185 F (85 C)`) | 100–212 °F | `schedule_temperature` (°C) |

Other NVS setting names listed by [TT] 1.2.26 that [SA] does not use: `wifimode`, `wificoun`, `wifiwascn`, `instfc`, `offset_temp`, `guide`, pre-boil (name not given), `otadis` (new: OTA disable), `langmig` (new: language migration).

Defaults when nothing is known (`coordinator.py:57-71`):
- `hold 30`, `hold_enabled 1`, `pre_boil 0`, `chime 0`, `altitude = HA elevation`, `language 0`, `units "C"`, `clock_mode 0`, schedule off.

### B.5 Firmware generations

`FirmwareMode` is one of `unknown`, `modern_temp`, `legacy_cli` (`api.py:82-87`).

Poll algorithm (`api.py:409-506`):
1. Probe `/temp` unless the mode is already `legacy_cli`. Legacy mode re-probes every 6 h (`LEGACY_TEMP_REPROBE_INTERVAL`, `const.py:32`) to detect in-place OTA updates.
2. If `/temp` gives valid JSON, set mode to `modern_temp` and skip `/cli?cmd=state`.
3. Otherwise fetch `/cli?cmd=state`. If it lacks the fields and contains `<form action="cli"`, raise `StaggInvalidResponseError("Kettle CLI returned only HTML form without state data, and /temp JSON endpoint failed.")` (`api.py:458-463`).
4. Fetch `prtsettings` unless it is already marked unsupported.

On 1.2.26+, [SA] README line 199: Fellow "disabled textual output on `/cli?cmd=prtsettings` starting with v1.2.26". Writes still work blind. Settings are cached in HA `Store` (`.storage/staggassistant_<stable_id>`) and updated **optimistically** from each command sent (`coordinator.py:275-332`), so dial changes made on the kettle are not seen.

Modern-mode derived fields (`coordinator.py:528-537`, `:612-623`):

| Field | Derived as |
|---|---|
| `is_docked` | `temp is not None`, i.e. not NaN |
| `no_water` | `state == "S_NoWater"` |
| `hold_flag` | `state.startswith("S_Hold")` |
| `in_pre_boil` | `state == "S_PreBoil"` |
| `target_reached` | docked, state ≠ `S_Off`, and (`temp >= temp_set - 0.5` or Hold) |

Firmware version comes only from BLE `c4b7` at setup time and is stored in the config entry as `sw_version` (`config_flow.py:248-249`, `entity.py:41-42`). It is not re-read from HTTP.

### B.6 Discovery (`kettle_discovery.py`)

1. **Find advertisements:** passive scan cache (`async_discovered_service_info(connectable=False)`). A device matches if its name matches `EKG-xx-xx-xx` or any advertised UUID is in the 3-UUID set (`:118-169`). If nothing is found, retry after 5 s (`:172-186`).
2. **BLE identity read** (`:224-292`):
   - `establish_connection(..., max_attempts=2, timeout=10)`.
   - Read `c4b4`, then `parse_status_record`. Return None if there is no IP.
   - Then read best-effort: `c4b9` (MAC string, normalised and stored as `wifi_mac`), `c4b8` (name), `c4b7` (firmware). Each is decoded up to the first NUL.
   - Disconnect.
3. **Validate the host over HTTP** (`async_validate_kettle`, `:483-531`). `/temp` JSON passes. Otherwise `/cli?cmd=state` passes if it contains `mode=` or `tempr=`. A form-only response gives `cannot_connect`.
4. **ARP fallback** if the BLE read fails (`:295-480`):
   - Candidate MACs: name suffix `aa:bb:cc`, last octet ±1/±2, BLE OUI + name suffix, BLE MAC and its last octet ±1/±2.
   - Read `/proc/net/arp`, else `ip neigh show`, else `arp -an`.
   - If nothing matches, send an empty UDP datagram to port 80 of every host in each local /24 (≤1024 hosts), wait 2.5 s, and re-read. Exact MAC matches are preferred over 3-octet suffix matches.
5. **Unique ID** is `wifi_mac` or the IP. The Bluetooth step updates an existing entry's IP, MAC and firmware when DHCP changes (`config_flow.py:262-300`).
6. **Repair:** after 5 consecutive failures, create a fixable repair issue `kettle_unreachable_<entry_id>` (`coordinator.py:151-184`, `const.py:34-35`).

### B.7 Safety interlocks

- Heat refused if:
  - no telemetry (`kettle_state_unknown`)
  - undocked (`kettle_undocked`)
  - `no_water` or `S_NoWater` (`kettle_no_water`)

  (`climate.py:123-142`)
- Changing the target while off never sends `ss S_Heat`. Re-heat after a target change is refused if the interlocks fail (`climate.py:160-172`; test `tests/test_firmware_v1226.py:272-287`).
- Command allowlist and blocklist (B.2). All GPIO, triac, wipe, reset and low-power commands are blocked.
- Dial long-press always sends release (`2u`) under `asyncio.shield` once `2d` was sent (`button.py:110-117`).
- `ss S_Hold` is explicitly not allowed.

### B.8 Entities exposed (27; README lines 41-74; translations EN/DE)

**climate**
- Kettle: modes OFF/HEAT, 40–100 °C, `hvac_action` HEATING/IDLE (Hold)/OFF.
- State strings mapped to OFF: `S_Off`, `S_Standby`, `S_NoWater`, `S_FAIL`, `S_OTA`.
- State strings mapped to HEAT: `S_Heat`, `S_StartupToTempr`, `S_PreBoil`, `S_Hold*`, and anything containing "Heat" except "HeatOff".
- See `climate.py:63-95`.

**sensor**
- Current temperature
- Target temperature
- State mode (enum `off`, `standby`, `heat`, `heating_to_target`, `pre_boil`, `hold`, `low_water`, `fail`, `ota`; `sensor.py:24-44`)
- Clock time
- Boil temperature (disabled by default)
- Schedule time (disabled by default)
- Schedule temperature (disabled by default)

**binary_sensor**
- Docked
- Low water
- Target reached
- Heating active
- Hold active
- Pre-boil active (disabled by default)

**button**
- Start timer
- Press main button
- Press menu button
- Rotate left
- Rotate right
- Sync time
- Reload data

**Extended entities** (all disabled by default):
- **switch:** Pre-boil.
- **number:** Hold time 0–60 min, Altitude 0–3000 m, Chime 0–10, Schedule temperature 40–100 °C.
- **select:** Clock style, Language, Units (`c`/`f`), Schedule mode (`off`/`once`/`repeat`).

---

## C. Disagreements and open questions

### C.1 Disagreements

1. **`c4b9` is the BLE MAC, not the Wi-Fi MAC.** [SA] stores `c4b9` as `wifi_mac` (`const.py:21`, `kettle_discovery.py:266-280`) and uses it as the config-entry unique ID and for ARP matching. [TT]'s live capture shows `c4b9` = `24:DC:C3:2C:10:F0`, while the owner-confirmed Wi-Fi MAC was `24:DC:C3:2D:10:F0`. These are adjacent but distinct, and [TT] warns "must not be normalized away". [SA]'s ±1/±2 candidates on the BLE MAC's **last** octet would not cover a 4th-octet difference. Its name-suffix candidate (`2d:10:f0`) still would.
2. **Byte 4 vs 16-bit target.** [LIB]/[BLE] treat byte 4 as °C×2 and bytes 5 and 7 as "unknown". [TT] says bytes 4–5 and 6–7 are single raw 16-bit encodings that include a unit/format flag. Byte 0 is the low byte of a change mask, not "status flags".
3. **Schedule over BLE.** [LIB]/[BLE] write schedule time and temperature (bytes 6, 8, 9) and a mode bit (byte 16 bit 3). [TT] says the parser has no write branch for those fields and does not confirm the mode bit. The libraries also clobber that bit themselves. [LIB]'s own comment says "can only enable once through BLE".
4. **Current temperature over BLE.** [FORUM] #2 (Murp) says he could "read the temperature". [BLE]/[LIB] say no real-time temperature is available. He may have meant the target.
5. **On/off over BLE.** [FORUM] #4 (Murp) says "I can turn on and off the heating", but the command "doesn't consider the set temp and will always boil to max heat" and the display stays in standby. That fits a raw actuator path such as [TT]'s `RT_Params` type 6 (GPIO 25 duty) rather than a state change. [BLE]/[LIB]/[TT] all say there is no proper BLE heat state route.
6. **`/cli` output on 1.2.26.** [TT] (static analysis) says `/cli` still returns "the command form plus CLI/log output". [SA] (hardware-tested) says 1.2.26 silenced it. Your 1.2.28 behaviour (form only) matches [SA].
7. **`settempr` verb.** [SA] requires `setsettingd settempr <F>` and blocks `setsetting settempr`. [WM] uses `setsetting settempr <F>`. [TT] lists `settempr` as a separate top-level CLI command (raw), plus `settempF` / `settemp2C`. Which forms work on 1.2.28 has not been tested here.
8. **On/off verb.** [SA] `ss S_Heat` / `ss S_Off`. [WM] `setstate S_Heat` / `S_Off`. `ss` is listed as an alias of `setstate`.
9. **`c4b4` offset 0.** [TT]'s `/api t=4` table calls it a "status timestamp/sequence word". [TT]'s own live capture and [SA] show it is the IPv4 address. [SA] parses bytes 4–5 big-endian; [TT] says `/api` records are little-endian.
10. **`S_PreBoil`.** [SA] maps it, but it is not in [TT]'s list of firmware `S_` strings. Those are `S_Heat`, `S_HeatOff`, `S_Hold`, `S_Calib_*`, `S_Check_Wireless_setup`, `S_FAIL`, `S_Finished`, `S_MenuExitToTempr`, `S_NoWater`, `S_OTA`, `S_OTA_Abort`, `S_OTA_Start`, `S_Off`, `S_OnOff`, `S_Set_clock`, `S_Standby`, `S_StartupMenu`, `S_StartupToMenu`, `S_StartupToTempr`, `S_Temperature`, `S_Time`, `S_TIMEOUT`, `S_clocK_menu`. [SA] has no mapping for `S_HeatOff`, `S_Finished` or the calibration states (they fall to OFF).
11. **Languages.** [LIB] knows 0–4. [SA] uses 0–6 (`ko` = 5, `ja` = 6). [TT] confirms 7 languages and "NV=4, left as Traditional Chinese".
12. **Hold range.** [LIB] says the kettle supports 0/15/30/45/60. [BLE] number entity and [SA] allow any 0–60. [BLE] README says "0-63" for the byte.
13. **Altitude max.** [BLE] README says 0–9999 m (line 109), but code clamps to 0–3000 (`kettle_ble.py:588`, `number.py:160`). [SA] uses 0–3000.

### C.2 Open questions

1. Does 1.2.28 keep the 1.2.26 GATT layout (`7aebf330` / `2291c4b1`–`b9`, same properties)? Does it require bonding (`USE_BLE_SECURITY_*` flags)? Not covered by any source.
2. On 1.2.28, is `c4b5` (or HTTP `GET /api?i=…,p=…,d=…,t=3,s=…`, the same 17-byte record) a usable way to **read back settings** that `prtsettings` no longer prints? It would fill [SA]'s blind spot (hold, chime, schedule enable, units, clock, altitude, language). [TT] documents `/api` on 1.2.26; nobody has tested it on 1.2.28.
3. Does a minimal-mask `c4b5` write (e.g. mask `0x0002` + target only) work, avoiding [BLE]'s clobbering of the clock and other fields? Firmware-backed per [TT], never tested.
4. Do schedule time and temperature writes over BLE take effect? [TT] says no write branch exists. [LIB]/[BLE] assume they do.
5. What transport did [FORUM] Murp use for "text commands" like `reset` (#7, #10)? It may have been the HTTP `/cli` (the thread only later "discovered" it, at #23), or a BLE characteristic. `c4b7` accepts 2–1024-byte writes with an unresolved consumer ([TT]). Not found.
6. What is in the `c4b4` 32-byte block besides SSID, and what are byte 38 values `0x06` / `0x22`? What is the `c4b1` 16-byte record content? Not found.
7. The `/api` query fields `i` (packed IPv4 destination), `p` (port) and `d` (lifetime) suggest the kettle can **push** real-time records to a host. The transport (UDP?) and content (does it include live temperature?) are not documented. The firmware also contains `ble_send_tempr`. Not found.
8. The real `prtsettings` line format. The `st: name = value` fixture in [SA] looks synthetic.
9. Does `ss S_Heat` on 1.2.28 honour the target and display state correctly? [WM] and [FORUM] #24 confirm it worked on pre-1.2.26 and 1.2.26-era firmware. Your note says `/cli` commands execute on 1.2.28, but which ones has not been recorded here.
10. Is [SA]'s blocklist complete for 1.2.28? It covers 1.2.26's new dangerous commands (`triactrace`, `lpsleep`, `lpnow`, `htest`, `hperiod`), but not `factory`, `httpfw`, `httpdwn`, `setpart`, `wifisap`, `wifista`, `wifistassid`, `bledis`, `max_duty`/`min_duty`/`set_period`. These are unreachable only because of the allowlist, which is what actually protects the kettle.
