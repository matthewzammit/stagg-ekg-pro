# bramboe/stagg-ekg-plus-ha: protocol reference (Fellow Stagg EKG Pro)

Source: https://github.com/bramboe/stagg-ekg-plus-ha (MIT), read at HEAD `3a4bd77f`
(2026-12-09, "Treat an expired hold (S_HEATOFF) as off (v1.5.0b3)"). This was a code read only.
No kettle was contacted.

Path shorthand: `cc/` = `custom_components/fellow_stagg/`. `file:N` means a line number in that file at the commit above.

Firmware generations as the code names them:
- **legacy / 1.1.x** (1.1.75SSP, 1.1.76SSP): `/cli` returns readable text output.
- **1.2.24, "muted"**: `/cli` executes but returns only the HTML form. The code treats this as unsupported for writes.
- **1.2.26+, "native"**: the CLI is muted, plus a JSON `/temp` endpoint, a binary settings endpoint `/api?...` and BLE writes.
  `native_firmware_supported()` accepts `1.2.N` with N >= 26 (so **1.2.28 is accepted**) since commit `5c7f06fa`
  (`cc/protocol.py:13-26`). Destructive actions (factory reset, native firmware upload) still require exactly `1.2.26`.

---

## 1. HTTP

### 1.1 Endpoints

| Endpoint | Method | Used for | Ref |
|---|---|---|---|
| `/cli?cmd=<cmd>` | GET | Legacy CLI. The command is `urllib.parse.quote_plus`-encoded, so spaces become `+`. `allow_redirects=False`, timeout 15 s. | `cc/kettle_http.py:475-486`, `:17` |
| `/temp` | GET | Native status JSON (1.2.26+) | `cc/native_http.py:32-35` |
| `/api?i=0,p=0,d=0,t=3,s=1` | GET | Native **17-byte binary settings record** (same layout as BLE B5, see 2.3). The query string is used literally, commas included. | `cc/native_http.py:11`, `:19-22` |
| `/api?i=0,p=0,d=0,t=3,s=1` | POST | Native settings write. The body is the 17-byte record with only the "select" mask bits for the fields being changed. | `cc/native_http.py:40-55` |
| `/` (root page) | GET | Firmware/partition page. It still answers on 1.2.24. | `cc/kettle_http.py:141-148`, parser `:521-541` |
| `/uploadfw` | POST | Firmware flash. The raw image is the request body (as on the kettle's own `/upload` page). Timeout 120 s. | `cc/kettle_http.py:156-173`, `:19` |
| `/upload` | (not requested) | Referenced only as the source of the upload format/2 MiB limit | `cc/kettle_http.py:24-25` |

The base URL must be `http(s)://host[:port]` with no credentials, query or path other than `/cli` (`cc/kettle_http.py:107-124`).

### 1.2 Native status: `GET /temp`
Parsing is in `cc/protocol.py:157-192`:
- The firmware emits bare `nan` for `"temp"` when the probe is disconnected (kettle lifted). The code rewrites
  only `"temp":nan` to `NaN` before `json.loads` (`protocol.py:163`). Any other malformed JSON is rejected.
- Required keys: `temp`, `temp_set`, `state`. `state` is upper-cased and must start with `S_` (`:171-175`).
- `temp` must be in 0-120 unless NaN, and NaN means `lifted=True, current_temp=None` (`:184-188`).
- `temp_set` must be in 40-100 (Celsius) (`:189`).
- `power = False` if `S_OFF`. `power = True` if the mode is one of `S_STARTUPTOTEMPR/S_HEAT/S_HOLD`. Otherwise
  `None`, which covers **S_NOWATER, S_HEATOFF, S_BOIL and anything unknown** (`:190`).
- `pwm` and `timestamp` are passed through. The comment says the timestamp unit is unconfirmed and it is
  diagnostics only (`:185-192`).
- On every native poll the code also reads `/api` and merges the settings (`native_http.py:36`).

Note on our sample: `{"temp":85.17,"temp_set":85.00,"state":"S_Hold",...}`. The firmware sends mixed case
(`S_Hold`) and the code upper-cases it. Their README says Wi-Fi drops during heat/hold on 1.2.26
(`README.md:19`, `:47`), but our 1.2.28 answered `/temp` in `S_Hold`. That behaviour may differ on 1.2.28 and
should be verified.

### 1.3 How state is read on each firmware generation
Selection logic is in `cc/transport.py:116-136`:
1. If a backend is already known, use it.
2. Otherwise try the legacy `/cli` poll. If `cli_muted` is set or no `mode=` was parsed, fall back to the native
   `/temp` + `/api` path and set `http_backend="native_http"`.
3. Muted detection (`cc/kettle_http.py:543-548`): the body contains `CLI Command` and is empty once `<form...</form>` is removed.
   After 3 consecutive muted polls a Repairs issue is raised (`cc/__init__.py:635-660`, `:899`).

- **Pre-1.2.24 (legacy):** each poll sends `state`, plus `prtsettings` (cached for up to 10 s while fast polling)
  (`cc/kettle_http.py:175-190`, `cc/const.py:18`). Everything is regex-scraped from the text (1.5).
- **1.2.24 ("silenced"):** the CLI answers with the form only. The root page still works. README: "No guaranteed
  control or recovery path. Native endpoints are unvalidated... writes are disabled" (`README.md:56`).
  `native_firmware_supported("1.2.24")` is False (`tests/test_protocol.py:167`), so BLE writes are refused.
- **1.2.26+:** `/temp` JSON + `/api` binary record, or BLE B1/B5 (section 2). The CLI still *executes* blind,
  and the code uses it for a few writes with readback through `/api` (1.4).

### 1.4 CLI commands sent (exact strings)
`<x>` means an argument. Unless marked "BLE", these go through `GET /cli?cmd=`.

| Command | Values / units | Firmware | Ref |
|---|---|---|---|
| `state` | Status text (parse in 1.5) | legacy | `kettle_http.py:181` |
| `prtsettings` | Settings text | legacy. Also BLE B6 probe | `kettle_http.py:188`, `kettle_ble.py:532` |
| `fwinfo` | `Current version: X` or `fw version X` | legacy | `kettle_http.py:136-139`, `:510-518` |
| `wifiprt` | Contains `m_our_device_name EKG-xx-xx-xx` | legacy | `kettle_http.py:499-507` |
| `pwmprt` | Keys `tempr setp out err integral cnt` | legacy | `kettle_http.py:462-473` |
| `setstate S_Heat` / `setstate S_Off` | Power | legacy | `kettle_http.py:297`, `:304` |
| `ss S_Heat` / `ss S_Off` (BLE B6, `\n`-terminated) | Power | 1.1.x over BLE | `kettle_ble.py:349` |
| `2` (BLE B6) | Power **toggle** (acts as a dial press) | 1.2.26+ over BLE | `kettle_ble.py:349`, `:386` |
| `setsetting settempr <F>` | **Whole °F**, 104-212. HA converts with `round(C*1.8+32)`. Verified via `temprT` in `state` | legacy | `kettle_http.py:312-324` |
| `setunitsc` / `setunitsf` | Units | legacy | `kettle_http.py:326-334` |
| `setsetting schedon <n>` | 0 = off, 1 = once, 2 = daily | legacy. Also blind on 1.2.26 HTTP and BLE | `kettle_http.py:340-377`, `wifi_controls.py:33-34`, `:91`, `:103`, `ble_extras.py:98`, `:108` |
| `setsetting Repeat_sched <n>` | 0/1 (1 = daily). Note the capital R | same | `kettle_http.py:344-346`, `wifi_controls.py:92`, `:100` |
| `setsetting schtime <n>` | `(hour << 8) \| minute` | legacy | `kettle_http.py:352-355` |
| `setsetting schtempr <F>` | **Whole °F** | legacy | `kettle_http.py:357-362` |
| `setclock <h> <m> <s>` | 24 h | legacy | `kettle_http.py:348-350` |
| `setdigital` / `setanalog` | clockmode 1 / 2 | legacy | `kettle_http.py:379-389` |
| `setsetting clockmode <0\|1\|2>` | 0 = off. On legacy 0 is followed by `refresh 2` | legacy. Also blind on 1.2.26 HTTP | `kettle_http.py:387-389`, `wifi_controls.py:133`, `:142` |
| `setsetting hold <min>` | 0 (off), 15, 30, 45, 60 | legacy | `kettle_http.py:391-393`, `select.py:23` |
| `setsetting boil <0\|1>` | Pre-boil | legacy | `kettle_http.py:395-397` |
| `setsetting chime <0\|1>` | Ready chime | legacy | `kettle_http.py:434-436` |
| `setsetting language <0-6>` | 0 en, 1 fr, 2 es, 3 zh-Hans, 4 zh-Hant, 5 ko, 6 ja | legacy | `kettle_http.py:450-452`, `const.py:48-56` |
| `setaltitudem <m>` | Meters, 0-3000, step 10 on legacy | legacy | `kettle_http.py:426-432`, `const.py:61-66` |
| `setaltitudef` / `setsettingd altitude` | Mentioned only. The code avoids `setsettingd altitude` because it "inherits whatever unit was last set" | - | `const.py:61-64` |
| `setsetting bricky <0\|1>` | Boot-time game flag (firmware setting #20) | legacy HTTP and BLE | `kettle_http.py:399-402`, `kettle_ble.py:455`, `:465`, `docs/bricky.md:3` |
| `setsetting otadis <0\|1>` | 1 = ask Fellow not to auto-update. Fire-and-forget, cannot be read back | 1.2.x (HTTP blind or BLE) | `kettle_http.py:438-448`, `kettle_ble.py:486-502` |
| `setsetting guide <0\|1>` | On-screen brewing guide. Not mirrored in B5 | BLE (post-reset) | `post_reset_setup.py:105-121` |
| `buz <freq_hz> <duty_13bit> <dur_ms>` | Their presets use duty 1000. BLE validation: 100-5000 Hz, duty 0-1000, 1-2000 ms, 1-8 tones per call | both | `kettle_http.py:404-415`, `ble_extras.py:29-42` |
| `buz sos` / `buz chime` / `buz rick` | Built-in patterns. `rick` is silent on 1.1.76SSP | both | `kettle_http.py:417-424`, `kettle_ble.py:98-100` |
| `buz` (bare) | Default beep | BLE | `factory_reset.py:135` |
| `refresh <mode>` | GUI redraw. Default `refresh 2` | legacy | `kettle_http.py:458-460` |
| `refresh` (BLE B6) | GUI refresh, sent with no argument | 1.2.26 BLE | `ble_extras.py:121-131` |
| `left` / `right` (BLE B6) | Bricky game input | 1.2.26 BLE | `ble_extras.py:121-131` |
| `1` (BLE B6) | "Menu click". Used to exit Bricky, which reboots the kettle | 1.2.26 BLE | `ble_extras.py:133-150` |
| `reset` | **Reboots** the kettle | both | `kettle_http.py:454-456`, `kettle_ble.py:469`, `factory_reset.py:112` |
| `setpart ota_<n>` | Select the boot OTA partition. Takes effect after `reset` | HTTP (legacy, or blind on muted) | `kettle_http.py:150-154` |
| `clrsettings` (BLE B6) | **Factory reset**: erase NVS, including Wi-Fi | 1.2.26 BLE only | `factory_reset.py:106` |
| `wifion`, `wifista`, `httpfw` | Sent by the Fellow app after provisioning. `httpfw` makes the kettle download firmware. **Never sent by this integration** | - | `ble_provisioning.py:14-16` |

The `send_cli` service only allows `state`, `fwinfo`, `prtsettings` and `pwmprt` (`cc/__init__.py:1028-1029`).

### 1.5 Legacy text parsing (`state` + `prtsettings`)
All regexes are case-insensitive, in `cc/kettle_http.py`:
- `mode=<S_X[+suffix]>`, e.g. `S_Heat+timer` (`:488-492`). Power and hold are derived from the part before `+`.
- Current temperature labels, in order: `tempr`, `tempsc`, `temps`. Target labels, in order: `temprT`, `tempsc`, `temps`.
  The format is `label=<num> [C|F]`, F is converted to C, and `nan` means no value (`:709-728`).
- Lifted: `tempr=nan` means True. `tempr=<num> C|F` means False (`:730-737`).
- `units=<0|1>`: 1 = C, 0 = F (`:550-554`).
- `clock=HH:MM` (`:753-756`) and `clockmode=<0-2>` (`:494-497`).
- `schtime=HH:MM` **or** `schtime=<int>`. The int form decodes as `hour=(v//256)%24`, `minute=v%256` (`:758-766`).
- `schtempr=<F int>`, accepted when 0 < v <= 250, then converted to C (`:768-770`).
- `schedon=<n>` (`:772-775`) and `Repeat_sched=<n>` (`:782-785`).
- `hold[=]<n>`, `boil[=]<n>`, `chime[=]<n>`, `language[=]<n>`. The `=` is optional (`:572-584`, `:602-606`, `:635-639`).
- `altitude[=]<num> [m|ft]` (`:586-600`).
- `temprB=<C>`: the altitude-adjusted boiling point (`:608-614`).
- `ketl= ho 0 wd 0 nw 0 ipb 0 bf 0 tr 0`: flag pairs (`:616-633`). Only `nw` (no water) is used (`:739-744`).
  The comment says `ipb` is lift and is not wired in. **The meaning of `ho`, `wd`, `bf` and `tr` is not documented.**
- `scrname=<file.png>`: the current screen (`:746-751`).
- Brew timer: `value=<n>` (a 3-2-1 pre-start countdown), `timer=<n>`, `time M:SS` and `Main: time M:SS temp ...`
  (`:641-707`). Timer mode is `S_Heat+timer`, started by a 3 s knob long-press (`:645`).
- **prtsettings format:** no sample is captured in the repo. The HTTP parsers above accept `key=value`. The BLE
  console probe expects lines matching `^\s*st:\s*(Repeat_sched|schedon|schtime|schtempr)\s+(-?\d+)`
  (`cc/schedule_probe.py:21`), which suggests prtsettings prints `st: <name> <int>`. Those two expectations conflict.
  Treat both as unconfirmed.
- Legacy scan fingerprint: the `state` body contains both `mode=` and `tempr` (`cc/config_flow.py:97-100`, `:228-233`).

### 1.6 State names (S_*) and flags
| Token | Where | Meaning (per code) |
|---|---|---|
| `S_OFF` (`S_Off`) | all | standby. BLE B1 state 0 |
| `S_STARTUPTOTEMPR` | all | "Heating up". B1 state 1. Counts as power on |
| `S_HEAT` (`S_Heat`) | all | heating. B1 state 5 |
| `S_HOLD` (`S_Hold`) | all | holding temperature. B1 state 7 |
| `S_NOWATER` | B1 8, native, legacy | dry-boil / no-water fault |
| `S_HEATOFF` | legacy | the hold timer has expired and the element is off. Counts as off since v1.5.0b3. Power-on goes through `setstate S_Off` first (`kettle_http.py:32`, `:294-303`, `tests/test_heatoff.py`) |
| `S_BOIL` | labels / climate only | "Boiling" (`sensor.py:48`, `climate.py:133`) |
| `S_ON`, `S_STANDBY` | labels only | (`sensor.py:43-45`). `S_STANDBY` is treated as power on in the legacy parser (`tests/test_heatoff.py:22`) |
| `+timer` suffix | legacy `mode=` | brew timer running |

B1 numeric map: `{0: S_OFF, 1: S_STARTUPTOTEMPR, 5: S_HEAT, 7: S_HOLD, 8: S_NOWATER}` (`cc/protocol.py:10`).
Values 2, 3, 4 and 6 are not mapped and show as `UNKNOWN_n`.

### 1.7 Native settings ("prtsettings" equivalent on 1.2.26+)
This is the same 17-byte record as BLE B5. See 2.3. Writes go through `NativeHttpClient._write` (`cc/native_http.py:40-55`):
POST the payload, then poll `GET /api` every 0.5 s for up to 8 s until the field matches. On failure it raises
`CommandUncertain` and never retries. Native HTTP writes cover target temperature, units, clock, altitude,
clock_mode, hold, language, chime_level, boil and disarmed schedule fields.
**Power is not written over native HTTP** (`cc/transport.py:184-198`).

Schedules on 1.2.26 over Wi-Fi (`cc/wifi_controls.py:55-111`) need standby and a valid clock:
1. Send `setsetting schedon 0` and `setsetting Repeat_sched 0` through blind `/cli`.
2. Read `/api` and require `schedule_enabled=False`.
3. POST the disarmed schedule record (mask 0x0004) to `/api`.
4. Read back time and temperature, and check that target, units and clock_mode are unchanged.
5. Send `setsetting Repeat_sched <0|1>`, read back again, then send `setsetting schedon <1|2>`.
6. Read back and require `enabled=True`.

**Once and Daily cannot be told apart on readback.** The record only exposes enabled/time/temperature (`README.md:79`).

### 1.8 Rate limiting, pacing and reboot concerns
- Polling: idle 5 s (clamped 3-120). Fast 1 s (clamped 1-15) while heating, while a countdown runs, or for 15 s after any
  command. It uses the idle rate when lifted or on hold (`cc/const.py:10-18`, `cc/__init__.py:83-86`, `:744-760`).
- During fast polling, `prtsettings` is cached for 10 s, which halves the request count (`cc/kettle_http.py:126-130`, `:183-190`).
- With BLE fresh, HTTP is polled only every 30 s. After an HTTP error it retries after 30 s (`cc/transport.py:147-160`).
- Root/firmware page: re-read every 120 s (`cc/__init__.py:894`).
- Poll retry: 2 attempts, 1 s apart (`cc/__init__.py:698-713`, `:892`).
- Per-client write lock plus a transport-wide command lock, so writes are serialized (`kettle_http.py:127`, `transport.py:28`).
- Sleeps: 0.15 s between chime tones, 0.1 s after `setsetting clockmode 0`, 0.5 s between legacy power-confirm polls
  (5 tries) (`kettle_http.py:298-310`, `:388`, `:407`, `:414`).
- Clock sync runs at most once per 60 s, and only if drift is at least 2 min. It also ticks every 1 min (`cc/__init__.py:779-809`, `:1300`).
- `otadis` is re-asserted at most every 6 h, and right after a detected version change (`cc/__init__.py:495-528`, `:906`, `:335-336`).
- Wi-Fi IP self-heal over BLE (B4 read) runs at most every 300 s (`cc/__init__.py:567-605`, `:909`).
- **Reboots** come from `reset`, `setpart` + `reset`, Bricky start/exit, `clrsettings` and firmware upload. They drop
  HTTP and BLE. The code treats `aiohttp.ServerDisconnectedError` after these as expected (`cc/__init__.py:365-368`, `:414-417`).
  A comment claims a reboot or update clears NVS-backed settings such as `otadis` (`cc/__init__.py:335`).
- **No write is ever retried automatically** anywhere: `CommandUncertain` is "never replay" (`cc/protocol.py:37-38`).
- The config-flow subnet scan sends `GET /cli?cmd=state` to every host in the local /24s **plus 8 hard-coded /24s**,
  with 25-way concurrency (`cc/config_flow.py:253-347`).

---

## 2. BLE

### 2.1 Services and characteristics
Kettle service `7aebf330-6cb1-46e4-b23b-7cc2262c605e` (`cc/manifest.json:22`, `cc/config_flow.py:89`).
Characteristics are `2291c4bN-5d7f-4477-a88b-b266edb97142` (`cc/protocol.py:9`, `cc/ble_provisioning.py:8-12`, `:39-42`):

| Char | Props used | Content |
|---|---|---|
| **B1** `2291c4b1-…` | notify | 16-byte quick status (2.2) |
| **B4** `2291c4b4-…` | read, write | Read: IPv4 (4 bytes, 0.0.0.0 when offline) + 2 bytes + SSID (32 bytes, NUL-padded). Write: `<HHI` config records (2.4) |
| **B5** `2291c4b5-…` | read, write, notify | 17-byte settings record (2.3) |
| **B6** `2291c4b6-…` | write (with response), notify | ASCII CLI console. Commands end in `\n`. **1.2.26 returns no console output over BLE** |
| **B7** `2291c4b7-…` | read | Firmware string, NUL-terminated, e.g. `1.2.26 C`, `1.1.75SSP C` |
| **B8** `2291c4b8-…` | read | Device name `EKG-xx-xx-xx`, which is also the DHCP hostname |
| **B9** `2291c4b9-…` | read | Wi-Fi MAC as text |

Provisioning service `021a9004-0382-4aea-bff4-6b3f1c5adfb4`: `ff50` prov-scan, `ff51` prov-session, `ff52`
prov-config, `ff53` proto-ver, `ff54` "prov_cst" (Fellow custom, unused), each with full UUID `021affNN-0382-4aea-bff4-6b3f1c5adfb4`
(`cc/ble_provisioning.py:8-9`, `:34-37`).
Advertised names are `EKG*`, `Stagg*` and `Fellow*` (`cc/manifest.json:4-25`). The code notes the kettle accepts
**one BLE connection at a time** (`cc/repairs.py:50-51`, `cc/config_flow.py:540-545`). README says to close the Fellow app (`README.md:49`).

**Auth/unlock:** none for the B-characteristics. No pairing, bonding, key or unlock write exists in the code.
The connect sequence just discovers services, reads B7 and B5, subscribes, and writes B4 (`cc/kettle_ble.py:164-203`).
Provisioning uses ESP-IDF protocomm security 1 with the stock PoP **`abcd1234`** (2.6).

### 2.2 B1 status record (16 bytes, notify)
From `decode_status`, `cc/protocol.py:134-154`:

| Offset | Type | Meaning |
|---|---|---|
| 0-3 | - | not interpreted. The comment says B1 omits the outer 4-byte record type |
| 4-5 | u16 LE | **sequence counter**. Duplicate or out-of-order frames are dropped: accept only if `0 < (seq-prev) mod 65536 < 32768` (`kettle_ble.py:133-134`) |
| 6 | u8 | state (1.6 map) |
| 7 | u8 flags | bit 3 (0x08) = the target uses the Celsius encoding. Other bits are uninterpreted |
| 8 | u8 | settings revision. A change triggers a B5 re-read (`kettle_ble.py:141-144`) |
| 12-13 | u16 LE | temperature = `raw/10 - 50` °C. **0 = probe invalid/NaN, which means lifted.** Must be 0-120 |
| 14 | u8 | target low byte. Decode `raw[14] \| (0x8000 if flags&8)` with the temperature encoding below. Must be 40-100 °C |
| 15 | i8 | signed PID output (-10 idle, up to 110 at full power). Read on **1.1.x only** (`kettle_ble.py:127-129`) |

Derived fields: `power` (0 means False; 1, 5 or 7 mean True; else None), `lifted = temp is None`, `hold = state==7`, `no_water = state==8`.
There is no checksum, just the sequence and revision counters.
A malformed B1 frame invalidates freshness (`kettle_ble.py:157-162`).
State is "fresh" only if a B1 frame arrived within 5 s, with an expiry timer at 5.1 s (`kettle_ble.py:102-104`, `:139`).

### 2.3 B5 settings record (17 bytes): BLE read/write/notify and native `/api`
From `cc/protocol.py:41-131`, `:195-220`. Bytes 0-1 are a **u16 LE mask**.
On read the mask says which fields are present and carries some value bits.
On write you set only the bits for the fields you are changing; other bytes are 0 and the firmware merges the rest.

| Mask bit | Field bytes | Meaning |
|---|---|---|
| `0x0001` | [2:4] u16 LE | altitude. If bit 15 is set: meters = low 15 bits. Else feet (x0.3048). Range 0-3000 m. Writes use meters with bit 15 set, in **30 m steps** |
| `0x0002` | [4:6] u16 LE | target temperature (encoding below) |
| `0x0004` | [6:8] temp, [8] minute, [9] hour | schedule fields |
| `0x0008` | (value bit) | schedule enabled. Writes leave it 0, which means disarmed |
| `0x0010` | [10] minute, [11] hour | clock. Seconds are preserved by the firmware |
| `0x0020` | [12] | clock_mode 0 = off, 1 = digital, 2 = analog |
| `0x0040` | [13] | hold minutes in {0, 15, 30, 45, 60} |
| `0x0080` | [14] | chime level 0-10. `chime` = level != 0 |
| `0x0100` | - | units selector (presence) |
| `0x0200` | (value bit) | units: set = C, clear = F |
| `0x0400` | - | boil selector |
| `0x0800` | (value bit) | pre-boil on |
| `0x1000` | [15] | language 0-6 |
| - | [16] | settings revision counter |

**Temperature encoding** (`decode_temperature`, `protocol.py:41-42`): if bit 15 is set, the value is `(raw & 0x7fff)/2` °C (half-degrees C).
Otherwise the raw value is whole **°F**. Payload builders:
- target: mask `0x0002`, [4:6] = `0x8000 | round(C*2)` (`:79-85`)
- F target (1.1.x when units=F): mask `0x0002`, [4:6] = whole °F 104-212 (`:88-95`)
- units: first two bytes `0x0300` (C) or `0x0100` (F) (`:128-131`)
- clock: mask `0x0010` (`:112-119`)
- schedule: mask `0x0004`, [6:8] `0x8000|round(C*2)`, [8] minute, [9] hour (`:99-109`)
- boil: mask `0x0400 | (0x0800 if on)` (`:210-213`)
- altitude: mask `0x0001`, [2:4] `0x8000|m` (`:206-209`)

A read is rejected unless both `0x0100` and `0x0002` are set (`:49-50`).

Worked example, a live 1.2.26 read (`tests/test_protocol.py:29`): `f7 17 00 00 68 00 c0 80 00 00 25 15 01 1e 00 00 06`
- mask `0x17f7`
- target `0x0068` = 104 °F = 40 °C. **The target is stored in °F even though units = C.**
- schedule temperature `0x80c0` = 96 °C at 00:00, disabled
- clock 21:37, clock_mode 1, hold 30, chime 0, language 0, boil off, revision 6

Write verification (BLE `kettle_ble.py:590-610`, native `native_http.py:40-55`): write once, then re-read B5 (or GET `/api`)
every 0.5 s for up to 8 s until the field equals the expected value. Target temperature is compared to `round(C*2)/2`.
Clock readback also accepts the next minute (`protocol.py:122-125`).

### 2.4 B4 config writes
Format `struct.pack("<HHI", type, sub, value)` (`kettle_ble.py:195-199`), sent on every connect:
- `(0, 0, random32)`: "New random session resets the dispatcher ordinal"
- `(3, 1, STATUS_INTERVAL_MS)` with 500: the B1 quick-status notify interval in ms (`kettle_ble.py:39`)

The code says "Do not touch debug or Wi-Fi settings" via other B4 types. Those types are **not documented** in the code.
They deliberately do not reset the interval on disconnect, because another app may use it (`kettle_ble.py:648-649`).

### 2.5 What BLE can read and write
- **Read:** status (B1), settings (B5), firmware (B7), name (B8), MAC (B9), IP and SSID (B4).
- **Write via B5:** target, units, clock, altitude, clock_mode, hold, language, chime level, pre-boil, disarmed schedule.
- **Write via B6 console:** power toggle `2` (1.2.x) or `ss S_Heat` / `ss S_Off` (1.1.x); `setsetting schedon|Repeat_sched|bricky|otadis|guide`;
  `buz ...`; `left`, `right`, `refresh`, `1`; `reset`; `clrsettings`; `prtsettings` (diagnostic only).

Power control rules (`kettle_ble.py:317-394`):
1. Require a *new* B1 notification after the request; a cached read does not count (`:205-218`).
2. If the kettle is already in the requested state, send nothing.
3. On only from `S_OFF`. Off only from `S_HEAT` or `S_HOLD`. Every other state, including `S_STARTUPTOTEMPR` and `S_NOWATER`, is refused.
4. Write once, then wait up to 15 s for B1 to show the new power state.
5. For Off on 1.2.x, if the kettle is still active after at least 3 advancing frames and at least 1.5 s, one follow-up `2` is allowed.
   The first press can just exit brew-time mode.
6. Never retry and never fall back to another transport.

Capabilities are probed from the characteristic properties (`kettle_ble.py:180-188`).

### 2.6 Wi-Fi provisioning over BLE
`cc/ble_provisioning.py` implements ESP-IDF `wifi_provisioning` with **security 1**: X25519 key exchange and AES-256-CTR, with PoP `abcd1234` (`:3-6`, `:32`).
1. Session (ff51), using a hand-rolled protobuf (`:61-115`):
   - Send `SessionCmd0{client_pubkey}`. The reply carries the device pubkey and a 16-byte random.
   - shared = X25519(priv, dev_pub) XOR sha256(PoP).
   - AES-CTR(key=shared, nonce=device_random) **one continuous keystream for the whole session**.
   - Send `SessionCmd1{verify = enc(dev_pub)}`. The reply carries `enc(client_pub)`, which must match (`:121-167`).
2. Config (ff52), encrypted:
   - `CmdSetConfig{ssid, password}`, response field 13 status 0
   - `CmdApplyConfig`, response field 15
   - Poll `CmdGetStatus` every 2 s for up to 45 s until `STA_CONNECTED` with an IP.
   - `STA_CONNECTION_FAILED` with reason 0 means wrong password; 1 means network not found (`:173-213`, `:282-314`).
3. Scan (ff50), in the same session: start (`pb_field(10, pb_field(4,120))`), poll status every 1 s for up to 20 s,
   then fetch results in batches of 8 (max 48), de-duplicated (`:317-452`).
4. Transfer pattern: write the request with response on the characteristic, then read the response from the same characteristic (`:257-260`).
5. The integration must unload itself first to free the single BLE link. It retries connect for 45 s (`cc/config_flow.py:535-571`).
6. It does not send `wifion`, `wifista` or `httpfw` afterwards (`:14-16`). Persistence across reboot is unconfirmed (`README.md:71`).
7. Verified by the author on 1.1.76SSP (`:6`).

---

## 3. Firmware tools (description only; dangerous)

- **Partition page** `GET /` (`kettle_http.py:520-541`) is parsed for:
  - `Current version: X`, `Running partition: ota_N`, `Boot partition: ota_N`
  - one line per partition: `partition '<name>' at <addr> size <sz> encr <n> state <state> fw version <ver>`
  - A slot is bootable if it has a version and its state is not `invalid` or `aborted`. `undef` is allowed (`:86-92`).
- **Switch/downgrade** (`transport.py:354-385`, `__init__.py:352-397`):
  1. `setpart ota_N` via `/cli`.
  2. Re-read `/`, and require `Boot partition` to equal the target, else stop with no reset.
  3. Send one `reset`.
  4. Wait up to 60 s for `Running partition` to equal the target.

  The UI path requires a working legacy CLI, a fresh standby check and confirmation (`config_flow.py:1164-1219`).
  A downgrade only works if the older image still sits in the *other* OTA slot. Nothing is downloaded.
- **Upload** (`kettle_http.py:39-64`, `:156-173`, `transport.py:338-352`, `__init__.py:399-434`):
  1. Validate the image: ESP magic `0xE9`, app-desc magic `0xABCD5432` at offset 0x20, version in desc[16:48],
     project in desc[48:80], which must equal `ekg-firmware`, and size at most 2 MiB (`0x200000`).
     **There is no signature, checksum or authenticity check**; the code relies on the kettle's own verification.
  2. POST the raw body to `/uploadfw` with a 120 s timeout. The kettle writes the inactive slot and reboots.
  3. Success means the other slot is running with the requested version within 120 s.
  4. Allowed on legacy CLI, or on native only when the current version is **exactly `1.2.26`** and in standby.
- **Lock firmware** (`switch.py:152-202`, `__init__.py:436-493`):
  1. Pin the running partition.
  2. If the kettle later boots the other slot (after an auto-update), run `setpart <pinned>` + `reset`.
  3. 10 min cooldown, at most 3 reverts per 24 h, then stop and notify the user.
  4. On muted CLI it runs **blind** and confirms only through partition readback. It skips if the last poll said
     power on, but **does not take a fresh standby reading before rebooting** (`README.md:115`, `__init__.py:455-457`).
- **Block auto-update / privacy:** `setsetting otadis 1` over `/cli` (blind) or B6 (`kettle_http.py:438-448`).
  - Per the code comments, the kettle only forwards this to Fellow as an `ota-enabled` header on its next check, and Fellow's server decides.
  - Default "share data with Fellow" = off, so it is re-asserted every 6 h (`const.py:23-28`, `__init__.py:495-545`).
  - The notification names the cloud host `qhderznbzup.firmware.fellowproducts.com` to block at the router or DNS (`__init__.py:541-542`).
  - The kettle downloads updates in the background to the other slot. A Repairs issue fires when the staged version is newer (`__init__.py:661-690`).
- **Factory reset** (`factory_reset.py`, `docs/factory-reset.md`, `config_flow.py:794-1050`):
  1. Runs over BLE only and requires B7 to report exactly `1.2.26`.
  2. Subscribe to B1 and require a fresh `S_OFF`. If the kettle is in `S_HEAT` or `S_HOLD`, send `2` first and wait for `S_OFF`.
  3. Persist a `reset_setup_pending` marker.
  4. Send B6 `clrsettings\n` once. If the link has not dropped within 10 s, send `reset\n` once.
  5. Per the firmware analysis in the docs, `clrsettings` runs the same NVS erase as the physical reset menu
     (handler `400d79ec` -> `400ec794`). It erases Wi-Fi and restores calibration. **It does not touch firmware or the boot partition.**
  6. Afterwards, reconnect and require empty IP and SSID in B4 as proof.
  7. Optionally re-apply starter settings over B5, plus `setsetting guide` over B6 (`post_reset_setup.py`).
  8. Never repeated. Not yet run end-to-end on a physical kettle (`docs/factory-reset.md:31-33`).
- **Risks the code itself flags:** reboot while heating; a bad image (no authenticity check); Fellow forcing updates
  despite `otadis`; a blind muted-CLI revert loop (capped at 3/day); NVS reset after an update; a partially applied
  schedule after an uncertain write.

---

## 4. Safety logic

- **Dry-boil / no water:**
  - Detected from B1 state 8, native `S_NOWATER`, legacy `nw` in `ketl=`, or a mode containing `NOWATER` (`kettle_http.py:739-744`).
  - Exposed as the `No water` binary sensor and the "Dry-boil detection" Yes/No sensor (`binary_sensor.py:136-143`, `sensor.py:118-127`).
  - BLE power-on is implicitly refused in `S_NOWATER`, because On is only allowed from `S_OFF`.
  - **There is no explicit no-water guard on the legacy HTTP power path, the `heat_to` service or the blueprints.**
- **Lifted detection:**
  - Native `temp: nan`, legacy `tempr=nan`, BLE B1 temp = 0. `None` or missing is never treated as lifted (`protocol.py:157-162`).
  - Effects: the current-temp sensor goes unavailable, ETA/smoothing reset, polling drops to the idle rate,
    and the `Kettle on base` sensor plus device triggers fire (`sensor.py:230-238`, `__init__.py:222-242`, `device_trigger.py`).
  - **There is no guard against turning heat on while lifted.** A lifted kettle reports `S_OFF`, so BLE On is allowed.
    The code relies on the firmware.
  - Lifted is *required* for Bricky (`kettle_ble.py:450-451`, `ble_extras.py:128-129`).
- **Guards before heating and other writes:**
  - Fresh-state requirement and source-state allowlist for BLE power (2.5).
  - Legacy power reads `state` first, goes `S_HEATOFF` -> `S_Off` -> `S_Heat`, and must confirm within 5 x 0.5 s (`kettle_http.py:287-310`).
  - Every write is read back and is never retried or sent through a fallback transport after dispatch (`transport.py:1`, `:387-432`).
  - Schedules, firmware changes and factory reset require standby.
  - `reset` via `/cli` requires idle or lifted (`transport.py:393-396`).
  - The setpoint range is 40-100 °C / 104-212 °F (`const.py:4-7`, `protocol.py:79-81`).
- **Commands blocked:**
  - `send_cli` uses a read-only allowlist (`__init__.py:1028`).
  - `httpfw`, `wifion` and `wifista` are never sent (`ble_provisioning.py:14-16`).
  - The B6 probe only sends `prtsettings` (`kettle_ble.py:530`).
  - Native firmware upload and factory reset are pinned to `1.2.26`.
  - Power over Wi-Fi on native firmware is refused (`transport.py:194-198`).
  - BLE writes are refused on 1.2.24.
- **Auto-off:** only via the blueprint (5). The integration itself has no auto-off timer.

---

## 5. Home Assistant entities and blueprints

All entities live on one device. Names come from `cc/translations/en.json`.

| Platform | Name (key) | Maps to | Ref |
|---|---|---|---|
| climate | Kettle (`kettle`) | HEAT/OFF = power. Target = target temp (step 0.5 °C / 1 °F). Presets `white_tea 79, green_tea 80, oolong_tea 91, pour_over_coffee 93, french_press 96, black_tea 98, boil 100` °C. `hvac_action` is HEATING for `S_HEAT`, `S_STARTUPTOTEMPR` or `S_BOIL` | `climate.py`, `const.py:35-43` |
| sensor | Current temperature | `current_temp`. A 5 s rolling mean with a 0.5 °C deadband; unavailable when lifted | `sensor.py:186`, `__init__.py:222-242`, `:896-897` |
| sensor | Brew timer, Time to target, Heating rate | Legacy timer; ETA and rate from a 30 s sample window | `sensor.py:111-162`, `__init__.py:191-220` |
| sensor | Wi-Fi (enum), Wi-Fi address, Bluetooth address, Connection used | Transport info | `sensor.py:183-191` |
| sensor | Power, Hold mode, Clock, Schedule, Unit type, Dry-boil detection, Firmware version (partition attributes), Device state (`Label (S_X)`), Internal PWM value (disabled by default) | Diagnostics | `sensor.py:164-201` |
| binary_sensor | Kettle on base, Heating, Water ready (hold, or temp >= target-0.5), No water, Firmware update staged | | `binary_sensor.py:115-156` |
| select | Schedule mode (off/once/daily), Clock display mode, Temperature unit, Hold duration (Off/15/30/45/60), Display language | | `select.py` |
| number | Schedule temperature (local until applied), Altitude (step 10 legacy / 30 native), Chime level 0-10 | | `number.py` |
| time | Schedule time (local until applied) | | `time.py` |
| switch | Sync clock, Pre-boil, Ready chime, Energy saving, Block auto-updates (`otadis`), Lock firmware (not in BLE-only) | | `switch.py` |
| button | Update schedule, Launch Bricky, Refresh screen, Play chime/SOS/Rick (built-ins), Play Mario/Happy Birthday (sent in batches of up to 8 tones) | | `button.py` |
| device trigger | `placed_on_base`, `lifted_off_base` | | `device_trigger.py` |

Services: `set_schedule`, `disable_schedule`, `update_schedule`, `heat_to`, `play_chime` (patterns `beep, double_beep, alert, error, sos, chime, rick`,
or free `notes` like `C5:200 E5:200 G5:400`, at most 32 notes), `send_cli`, `install_firmware`, `get_settings_snapshot`, `start_ble_trace`/`get_ble_trace`
(10-120 s), `probe_schedule_console`, `set_existing_schedule_mode`, `restore_standby_display` (`cc/services.yaml`, `cc/__init__.py:917-1220`).

Energy saving (`cc/energy_saving.py`): sets clock_mode 0 (lets the backlight time out in standby), caps hold at 15 min,
and turns pre-boil off. It saves the previous values and restores only fields the user has not changed since.

Blueprints (`blueprints/automation/`):
- `fellow_stagg_auto_off.yaml`: when the climate entity has been `heat` for N minutes (1-240, default 30), set `hvac_mode: off`.
- `fellow_stagg_notify_ready.yaml`: when Water ready turns on, call a notify service and optionally `fellow_stagg.play_chime` with `beep`.
- `fellow_stagg_wake_up.yaml`: at an `input_datetime` time (optionally weekdays only), set the temperature (default 96 °C),
  wait 1 s, set `heat`, then optionally wait (up to 15 min) for current >= target-0.5 and play `double_beep`.

---

## 6. What to reuse, and what looks fragile or wrong

### Reuse
- **The `/api?i=0,p=0,d=0,t=3,s=1` binary settings endpoint (GET/POST)** plus the B5 record layout and the mask-select write
  semantics. This is probably the most useful piece for a 1.2.28 kettle with a muted CLI: it gives readable and writable
  settings with no console output needed.
- The `nan` -> `NaN` JSON fix-up limited to `"temp"`, and "NaN means lifted, missing does not" (`protocol.py:157-167`).
- The muted-CLI detector (`kettle_http.py:543-548`) and the idea of blind `/cli` writes verified by a separate readback (`wifi_controls.py`).
- Write-once, read-back, never-replay discipline, with a `CommandUncertain` outcome distinct from failure.
- BLE B1 freshness: a sequence-number window, a 5 s staleness expiry, and requiring a new frame after the request before acting.
- BLE power as a toggle (`2`) gated by a source-state allowlist, plus the second-press rule for brew-time.
- B4 `(3,1,ms)` to raise the B1 rate to 500 ms. B4 read for IP and SSID, used for IP self-healing.
- Partition-page parsing and `slot_bootable`, which are useful read-only diagnostics even if firmware is never touched.
- The firmware-image sanity check (`ekg-firmware` project name) as a guard, if uploads are ever considered.
- `clock_readback_matches` minute-rollover tolerance. Clock sync only when drift is at least 2 min.

### Fragile or wrong
- **Power over Wi-Fi on native firmware is not implemented.** Their premise is that Wi-Fi drops in heat/hold on 1.2.26.
  Our 1.2.28 `/temp` answered in `S_Hold`, so that premise needs re-testing on 1.2.28.
  No HTTP power command for native firmware exists in the repo. Whether `/cli?cmd=setstate+S_Heat` executes blind on 1.2.x is **not tested in the code**.
- Native `power` is `None` for `S_HEATOFF` and `S_NOWATER`. The v1.5.0b3 `S_HEATOFF` = off fix only applies to the legacy parser (`protocol.py:190` vs `kettle_http.py:32`).
- B1 numeric states 2, 3, 4 and 6 are unmapped. The meaning of the `ketl` flags other than `nw` and `ipb` is unknown.
- **prtsettings format is unconfirmed**: the HTTP regexes expect `key=value` while the BLE probe expects `st: key value`.
  Several regexes are loose (`\bhold`, `\bboil`, `\btime`) and could match unintended tokens.
- Factory reset and native upload hard-require `1.2.26` and would refuse 1.2.28, while other writes accept >= 1.2.26.
- Lock firmware's muted-CLI auto-revert reboots based on the *last* poll's power state, with no fresh standby check (admitted in `README.md:115`).
- The network scan hits 8 hard-coded /24s plus local subnets with `cli?cmd=state`. Its fingerprint requires legacy output,
  so **it cannot find 1.2.26+ kettles** (`config_flow.py:228-233`, `:318-326`). DHCP and zeroconf use `_probe_kettle`, which does try native.
- Buzzer limits are inconsistent:
  - `parse_chime_notes` clamps to 50-5000 Hz, but BLE rejects anything under 100 Hz (`const.py:121` vs `ble_extras.py:33`).
  - The post-reset tune uses duty 4000 while BLE chime validation caps duty at 1000 (`post_reset_setup.py:139` vs `ble_extras.py:33`).
  - The legacy HTTP chime path has no length limit.
- `heat_to` and climate presets pass `int(round(C))`, which loses the 0.5 °C resolution that native/BLE supports (`__init__.py:1100`, `climate.py:203`).
- B1 target uses only the low byte `raw[14]`. That is fine for half-°C up to 127.5 °C and for °F up to 255, but higher bytes are ignored.
- The legacy target is whole °F, so Celsius targets are quantized to about 0.56 °C. Note too that B5 stores the target in °F while units = C (worked example in 2.3).
- **Docs and code disagree:**
  - README says "Current version: 0.6.5" but `manifest.json` says `1.5.0b3`.
  - README describes Exit Bricky, Bricky left/right buttons and a "Bricky status" sensor, but `button.py` only creates
    Launch and Refresh, and `sensor.py` has no Bricky status (`button.py:32-37`).
  - The Repairs "learn more" link points to `docs/CLI_TESTING.md`, which is not in the tree (`__init__.py:654`).
- `device_trigger.py:42-52` comments that the device identifier is `base_url`. Since migration v2 it is `entry_id`.
  It still works only because unique_ids are entry_id-prefixed.
- Provisioning PoP is the public default `abcd1234`, so anyone in BLE range during setup mode can provision the kettle.
  The kettle has no authentication on any HTTP endpoint or BLE B-characteristic (`README.md:125`).
