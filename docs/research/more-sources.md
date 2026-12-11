# More sources: EKG+ BLE lineage, the "native HA integration", the EKG Pro forum (post 16 onward), Smarter

Research date: 2026-12-11. Reading only. No kettle or other LAN device was contacted.
This note lists only what the two existing notes (`bramboe.md`, `ble-and-staggassistant.md`) do not already cover, plus pointers where these sources confirm or contradict them.

## Access problems (read this first)

- **Reddit (sources 1 and 3) could not be read.**
  - `curl -A 'research-script/1.0' …/.json` returned Reddit's HTML "blocked by network security" page for both threads.
  - `old.reddit.com` returned an empty body.
  - WebFetch refuses `www.reddit.com`.
  - I did not try to get around the block (for example with a browser user agent).
  - What follows about these two posts is inferred from pages that link to them. Each inference is labelled.
- **Discourse JSON API** (`/t/<id>.json`) answered `{"errors":["You've performed this action too many times, please try again later."]}`, then a Cloudflare HTML page. The forum threads were read through WebFetch instead. WebFetch summarises the page and cannot quote more than about 125 characters, so forum quotes below are short.
- Pages followed one level deep:
  - github.com/tlyakhov/fellow-stagg-ekg-plus, linked from levi issue #6 and from forum 653995 #4
  - github.com/calvinmclean/stagg-ekg-plus, which links source 1
  - community.home-assistant.io/t/653995, pages 1 and 2. This is a second EKG Pro thread, turned up by a search and linked from several of the threads read. It is not in the existing notes.
  - github.com/kbirger/ha-smarter-integration, linked from source 6

---

## Source 1: reddit r/homeassistant `ek47k2` "BLE reverse engineering a Fellow Stagg EKG kettle"

- **Read status:** blocked (see above). Contents not read directly.
- **Model and transport (inferred):** EKG+ over BLE.
  - The post is from about January 2020. EKG Pro came out in 2022 (per TechCrunch in a search result).
  - calvinmclean/stagg-ekg-plus (MIT, last push 2021-10-02) says "A lot of the information used to create this program came from this post", linking `ek47k2`. That repo is EKG+ BLE only.
  - Forum 653995 #18 also links it.
- **Licence:** n/a (forum post).
- **Technical content:** the facts below come from calvinmclean's README and tlyakhov's README, both written from the same 2020 work. They are **EKG+ only** and do not apply to the EKG Pro.
  - Service `00001820-0000-1000-8000-00805f9b34fb`, characteristic `00002A80-0000-1000-8000-00805f9b34fb`.
    - tlyakhov: the BLE module maker is "Enzytek", with a Qualcomm SoC and a "Serial Port Service".
  - gatttool session from calvinmclean:
    - write handle `0x000d`; CCCD `0x000e`, enabled with `char-write-req 0x000e 0100`
    - auth: `char-write-cmd 0x000d efdd0b3031323334353637383930313233349a6d`
    - on: `efdd0a0000010100`
    - off: `efdd0a0400000400`
- **Safety, water level, clock and firmware:** not found (could not be read).

## Source 2: github.com/levi/stagg-ekg-plus-ha

- **Model and transport:** **EKG+ over BLE only.** `manifest.json` names "Fellow Stagg EKG+". The device model is `Stagg EKG+`.
- **Licence:** MIT.
- **Revision read:** HEAD `1c2c9b42` (2026-05-05). Manifest version `0.2`. Domain `fellow_stagg`.
  - It shares the domain name `fellow_stagg` with bramboe, whose repo is a fork-in-name of this one (`bramboe/stagg-ekg-plus-ha`).
- **Protocol** (`const.py`, `kettle_ble.py`):
  - `SERVICE_UUID = "00001820-0000-1000-8000-00805f9b34fb"`, `CHAR_UUID = "00002A80-0000-1000-8000-00805f9b34fb"`
  - `INIT_SEQUENCE = bytes.fromhex("efdd0b3031323334353637383930313233349a6d")`. This is `ef dd 0b` + ASCII `"012345678901234"` (15 bytes `30 31 … 34`) + `9a 6d`. It is written once after every connect.
  - Command: `ef dd 0a <seq> <type> <value> <(seq+value)&0xff> <type>`. Type `0` = power (`1` on, `0` off). Type `1` = temperature as a whole number in display units.
  - Client clamps: °F 104-212, °C 40-100.
  - Polling: connect, `start_notify`, `sleep(2.0)`, `stop_notify`, then parse the frames received.
    - Default poll is 5 s (min 5, max 60). A user-settable "Polling Interval" number entity was added in PR #9.
    - 200 ms debounce between writes. `establish_connection(max_attempts=3)`.
  - Notification parsing assumes pairs: a 3-byte header `ef dd <type>`, then a payload notification. Types:

    | Type | Meaning |
    |---|---|
    | 0 | power |
    | 1 | hold |
    | 2 | target temp + unit (`1` = F) |
    | 3 | current temp + unit |
    | 4 | "countdown" (low byte only, which is a bug; see source 4) |
    | 8 | position (`0` = lifted) |
- **Safety:**
  - No guards at all. Power on is sent with no lifted, no-water or state check.
  - Writes are not read back.
  - Polls return `None` or `{}` on any error. Issue #5 shows `'NoneType' object has no attribute 'get'` crashes in `number.py:64` (1,789 log lines in one day on an ESP32 proxy).
- **Connectivity fact** (PR #10, merged 2026-05-05):
  - "After a few minutes idle, the kettle stops broadcasting BLE advertisements". The code comment says about 3 min.
  - "The kettle still accepts directed connections by address even when it isn't advertising."
  - The fix writes the cached `BluetoothServiceInfo` into the private `scanner._previous_service_info`.
  - This is EKG+ behaviour. The EKG Pro is not covered.
- **Issue #6** (2025-12-19, "How was the init sequence determined? for EKG Pro research"):
  - levi: "The easiest way is to decompile the Android app and find the ble source."
  - snicker points to tlyakhov `StaggKettle.cc:20` as the origin of the init sequence.
  - **bramboe** (2026-01-08): "I wired up my iOS app with Apple's blue dev tools… No commands for on/off switch and no clear commands setting temp or timers", and links `https://sharetext.io/9fa1ac60`.
    - The forum 863026 #22 attributes the same paste to "Murp". Murp and bramboe are probably the same person (inference).
    - The paste is already known to be 404 (existing note).
- **Issue #8:** the hold countdown is 16-bit little-endian, 3600 s with hold on and 300 s with it off. samwiseg0 replied there, advertising his integration (source 4).
- **EKG Pro relevance:** none, apart from the lineage above.
- **Clock, altitude, schedule, units, chime, pre-boil, firmware versions:** not found.

## Source 3: reddit r/homeassistant `1ua0us1` "Native Home Assistant integration for the Fellow…"

- **Read status:** blocked. Title and contents not read directly.
- **What it announces (inferred, high confidence):** **samwiseg0/ha-stagg-ekg-plus** (source 4).
  - That repo's GitHub description is word for word "Native Home Assistant integration for the Fellow Stagg EKG+ kettle over Bluetooth LE (HACS, no bridge required)". The post's URL slug matches its start.
  - The repo was created 2026-06-18. That is the same day samwiseg0 advertised it in levi issue #8, and it fits the post id `1ua0us1` (mid-2026).
- **Model and transport:** **EKG+ over BLE, not the EKG Pro.** The repo README says "**Not supported:** the **Fellow Stagg EKG Pro** (a different, WiFi-based kettle with its own protocol)".
- **Heading into HA core?** **No evidence.**
  - "Native" means "a native HA custom integration with no Homebridge or Pi bridge" (AGENTS.md: "There is **no separate server/bridge/add-on**").
  - Distribution is HACS. It has been in the **HACS default list** since v0.7.7.
  - No HA core PR, quality-scale file or core reference appears in the repo or its 55 issues and PRs.
  - Caveat: the Reddit text itself could not be read.

## Source 4: github.com/samwiseg0/ha-stagg-ekg-plus

- **Model and transport:** **EKG+ over BLE.** It explicitly excludes the EKG Pro.
- **Licence:** **GPL-3.0.** Copying code into our library would bring copyleft obligations. Facts and protocol knowledge are fine to use.
- **Revision read:** HEAD `2b5d4431` (2026-12-07). Version `0.8.0` (released 2026-11-09). Domain `stagg_ekg_plus`. `iot_class: local_push`. HA 2026.3+.
- **Discovery:**
  - manifest matches `service_uuid 00001820-…` or `local_name FELLOW*`. The kettle advertises e.g. `FELLOW46B9`, i.e. `FELLOW` + the last 2 MAC bytes.
  - Compare the EKG Pro: `EKG-xx-xx-xx`, advertising service `021a9004-…` (existing note).
- **Protocol** (`api.py`, `.claude/rules/protocol.md`, "verified against real hardware", live capture 2026-06-22):
  - Same UUIDs, `INIT_SEQUENCE` and 8-byte command as source 2. `seq` starts at 1 after connect and wraps at 256. Writes use `response=False`.
  - Lineage claim: the protocol is the Acaia/pyacaia `0xefdd` family (old Acaia scales use the same char `00002a80`). It is simplified: no length byte and no trailing checksum on state frames.
  - State frames stream **about once a second** in a fixed cycle `04 05 03 02 00 01 06 07 08`. A lost notification splices a header onto the wrong payload. The fix applies a frame only if the next frame is its successor in the cycle (issue #46: "93 while off, negative, °F flips").
  - Frame table (payload values usually sent twice):

    | Type | Meaning | Example |
    |---|---|---|
    | `00` | power | `010100` |
    | `01` | hold slider position. **Flickers** as the element cycles at setpoint | `010100` |
    | `02` | target `[value, unit]` x2, unit `01` = F | `d001d001` = 208 °F |
    | `03` | current temperature, same layout | `53015301` = 83 °F |
    | `04` | auto-off countdown, **u16 LE seconds** sent as `[lo,hi]` x2, e.g. `10 0e 10 0e` = 3600. 3600 with the hold slider on, 300 (5 min post-boil warm) with it off. Counts to 0, then the kettle powers off | |
    | `05` | constant marker | `ffffffff` |
    | `06` | "holding temp": true only once at target and maintaining. Stable. Drives "Holding temp" | `000000` |
    | `07` | constant | `000000` |
    | `08` | base presence: **`01` = on base, `00` = lifted** (verified by a lift test). Exactly 3 bytes. A one-time ~11-byte auth echo `09640202…` also arrives as type `08` and must be ignored | |
  - **Current temperature reads 0 °C while the kettle is not measuring**, i.e. when off, **or on but lifted**. That is raw `0x00` in °C and `0x20` (32) in °F. It is decoded to `None` (v0.7.9 fixed a °C bug).
  - Setting a target below the minimum is clamped up by the kettle ("verified live: 95->104, 100->104 F").
  - **Hold and units cannot be set over BLE** on the EKG+. They are physical-only.
  - **One BLE connection at a time.** The kettle stops advertising while connected. An idle kettle on the base advertised about 11 times a second (local adapter, 2026-11-09).
- **Client pacing and robustness** (`coordinator.py`, `connection.md`, `api.py`):
  - Writes are serialised by an `asyncio.Lock`.
  - Only BlueZ `org.bluez.Error.Failed` / `InProgress` are retried, with backoff `0, 0.25, 0.5, 1.0` s.
  - 15 s timeout on subscribe+auth. On failure it disconnects so the single slot is not held.
  - Keep-alive watchdog of 20 s based on the last notification.
  - On-demand mode disconnects 10 s after the kettle reports off. A probe disconnects after 5 s.
  - Optional background probe every 60/120/300 s catches a physical power-on, which is "not broadcast" in adverts.
  - The "Reachable" sensor goes false after 300 s with no advert and no connection.
  - Reassembly buffer capped at 512 bytes.
  - Troubleshooting note: "`[Errno 12] Out of memory`" comes from the host BT adapter under load, not from the kettle.
  - README suggests "If it stays off, power cycle the kettle", which implies the EKG+ BLE stack can wedge. No cause is given.
- **Safety:**
  - **No pre-heat guard.** `set_power(True)` is sent regardless of `lifted` or hold state.
  - No dry-boil or no-water signal exists in the EKG+ frame set (not found).
  - The auto-off countdown is the firmware's own safety timer.
- **Clock, altitude, schedule, chime, pre-boil, language:** not on the EKG+ (not found).
- **Firmware versions:** not covered. EKG+ firmware is never read.

## Source 5: community.home-assistant.io/t/863026, post 16 onward

The existing note already covers this thread (#1-#26; no page 2). As of today there is still nothing after **#26** (2026-01-29).

| # | Author | Date | Content |
|---|---|---|---|
| 16 | mill7 | 2025-05-16 | Relays **Fellow support's reply**: "At this time, we have no plans to add remote control to the kettles" |
| 17 | davesmitty | 2025-06-15 | Status alone would be useful |
| 18 | BugFixer | 2025-10-26 | Asks for code |
| 19 | Murp | 2025-10-28 | None of the extracted BLE commands gives a **safe** on/off |
| 20 | breiflabb | 2025-11-05 | codeberg ekg-pro-ble-lib (covered as [LIB]) |
| 21 | snicker | 2025-12-19 | Asks about the EKG+ init sequence (see source 2, issue #6) |
| 22 | Murp | 2025-12-31 | sharetext paste (404) |
| 23 | Willmac16 | 2026-01-26 | Accepted answer: HTTP `/cli` with `help` and `prtsettings` (covered) |
| 24 | Murp | 2026-01-26 | Confirms it works |
| 25 | fabiankirchen | 2026-01-28 | staggassistant (covered) |
| 26 | Murp | 2026-01-29 | Building a CLI-based HACS add-on, i.e. what became bramboe (inference) |

- **Model and transport:** EKG Pro, BLE, then Wi-Fi.
- No new UUIDs, bytes or firmware versions in #16-#26.

### Bonus: second EKG Pro thread, community.home-assistant.io/t/653995 "Fellow Stagg EKG Pro Kettle (Espressif) integration"

26 posts over 2 pages, 2023-12-11 to 2026-03-01. Not in the existing notes. New facts:

- **#7 Dvvarf (2024-12-09): a second live `c4b5` / `t=3` settings sample.**
  - Raw: `f7170080c880c0800000060c001e01003b`. Decoded by me with the bramboe layout:

    | Field | Raw | Value |
    |---|---|---|
    | mask | `0x17F7` | Celsius value bit set, schedule off, pre-boil off |
    | altitude | `0x8000` | 0 m |
    | **target** | **`0x80C8`** | **bit 15 set, so `0xC8/2` = 100.0 °C** |
    | schedule temperature | `0x80C0` | 96.0 °C |
    | schedule time | | 00:00 |
    | clock | | 12:06 |
    | clock mode | | 0 (off) |
    | hold | | 30 |
    | chime | | 1 |
    | language | | 0 |
    | last byte | `0x3B` | 59 |
  - Dvvarf calls byte [4] "half a degree C per tick", byte [13] hold minutes, byte [10] a "request/response counter" (it is actually clock minute), and **byte [16] "appears to be a checksum"**.
- **#11 Murp (2025-02-19): the "different" BLE UUIDs are just the provisioning service printed byte-reversed.**
  - Murp posted service `B4DF5A1C-3F6B-F4BF-EA4A-820304901A02` and characteristics `…820350FF1A02` to `…820354FF1A02`.
  - I checked: these are the byte-reversed forms of `021a9004-0382-4aea-bff4-6b3f1c5adfb4` and `021aff50…ff54` (the ESP-IDF provisioning service). They are not a separate protocol. A BLE tool showing UUIDs little-endian would produce this.
- **#5 Murp (2024-01-07):** "The Pro version also doesn't have BLE connectivity, only Wifi". **This is wrong**: every later source uses BLE on the Pro.
- **#16 Murp (2025-11-13):** the ESP32 is reachable only by opening the kettle, "which damages the label on the bottom". On/off was not capturable over BLE; temperature and settings were.
- **#19 danupshaw (2026-02-14):** praises staggassistant's real-time temperature and remote on/off. Wishes the kettle could sense water level "when it was more than empty". This is user confirmation that **the Pro has no water-level sensor**, only the empty state.
- **#22-#26 (2026-02/03):** bramboe's integration exposes `sensor.fellow_stagg_ekg_pro_kettle_position` for on/off-base. Base triggers were added after a request. Covered by bramboe's `device_trigger.py`.
- **#20:** Murp links github.com/bramboe/stagg-ekg-plus-ha as "fairly complete". This suggests Murp and bramboe are the same person (inference).
- No firmware versions, HTTP endpoints, rate limits, crashes or dry-boil details in this thread.

## Source 6: community.home-assistant.io/t/742064 "Custom Component: Smarter Kettle and Coffee"

- **Relevance: none for the protocol.** This is a different brand: **Smarter iKettle 3.0 (SMKET01)**. Fellow is never mentioned in page 1.
- **Repo:** github.com/kbirger/ha-smarter-integration, **MIT**, `iot_class: cloud_push`, requirement `smarter-client==0.2.4`. It is **cloud-only** (Smarter account sign-in).
- **Archived.** The README says the vendor "broke their devices and first party as well as third party control". The only remaining route is replacing the PCB with an ESP32.
- **Things the Smarter kettle has that the Fellow lacks:**
  - a "Water Level" sensor, which the author notes "May not always be correct. The kettle requires periodic calibration"
  - "Kettle is Present" (on base)
  - keep-warm time
  - none of these carry over to Fellow
- **Lesson for us:** a cloud dependency can be removed by the vendor. This supports a local-only design and supports keeping the `otadis` / firmware-pin work (bramboe) in mind.

---

## New for our library

### Safety behaviour

- **Dry-boil / no water:**
  - None of the six sources adds anything for the EKG Pro beyond `S_NoWater`, B1 state 8 and `ketl nw` (existing notes).
  - The EKG+ frame set has **no** no-water signal at all.
  - Fellow support (863026 #16): "no plans to add remote control to the kettles". **There is no vendor-supported remote-heat path, so any remote heat is unsupported use.**
- **Lifted / on-base:**
  - EKG+ only: type `08` (`01` = on base), and the current temperature reads raw 0 °C / 32 °F when lifted or off.
  - For the Pro, the existing notes (NaN temperature, B1 temp 0) already cover it.
  - Design pattern worth copying: **treat a sentinel temperature as "not measuring" rather than as a real value.** On the Pro, B1 raw `0` and `/temp` `nan` play this role.
- **Overheating:** not found in any of the six sources.
- **Firmware auto-off timer** (EKG+, frame `04`): 3600 s with hold, 300 s without, then the kettle powers itself off.
  - The Pro analogue is the B5 hold minutes plus `S_HeatOff` (existing notes). Whether the Pro also exposes a live countdown: not found.
- **Request rates and crashes:**
  - EKG+ stops advertising after about 3 min idle but accepts directed connects (levi PR #10).
  - EKG+ streams state about once a second while connected.
  - One central at a time.
  - A wedged kettle may need a power cycle (samwiseg0 README).
  - Client-side `None` handling crashed HA in levi (#5). This is a client bug, not a kettle crash.
  - No source reports a client crashing or rebooting an EKG Pro beyond what the existing notes list (`reset`, Bricky, and so on).
- **Lost-notification splicing** (samwiseg0 #46): when the transport fragments, a frame can be misattributed and give bogus temperatures. For the Pro, bramboe's B1 sequence-number window already guards this. Keep it, and never act on a single unsequenced frame.

### Detecting water before heating

- **No source documents a water-level or water-presence reading on either kettle.** 653995 #19 is a user confirming the Pro cannot sense level.
- The only "before heating" approach found is **external**: tlyakhov (EKG+) used an FSR-402 force sensor under the kettle (`fillThreshold = 3.0` oz) and refused remote "on" below it (`"FILL LEVEL TOO LOW!"`, `src/main.cc:147-151`).
- Our options therefore remain:
  - require on-base (not NaN), state `S_Off`, and not `S_NoWater`
  - rely on the firmware dry-boil cut-out
  - optionally add an external scale or weight sensor

### Clock, altitude, schedule, hold, units, chime, pre-boil

- **New live sample** `f7170080c880c0800000060c001e01003b` (653995 #7). It confirms bramboe's target encoding: **bit 15 set means half-°C**, here `0x80C8` = 100.0 °C.
- **Disagreement inside `ble-and-staggassistant.md`:**
  - That note decodes [TT]'s sample target `0x00C6` as "99.0 °C under the /2 rule".
  - Under bramboe's rule (bit 15 clear means whole °F) it is **198 °F ≈ 92.2 °C**, and bramboe's own 1.2.26 sample (`0x0068` = 104 °F) supports the °F reading.
  - The new sample is consistent with bramboe. **Treat [LIB]'s "byte 4 = °C x 2, byte 5 unknown" as wrong.** Byte 5 is the high byte and carries the unit flag.
- **Byte 16:**
  - Dvvarf calls it "a checksum".
  - bramboe and [TT] call it a settings revision/ordinal counter. The samples `04`, `06` and `3B` look like counters, not checksums. Treat it as a counter.
- **Units and hold on the EKG+:** not writable. **On the Pro they are writable** via B5 / `/api` (existing notes). Do not mix up the two models' limitations.
- Schedule, chime, altitude, clock: nothing new beyond the existing notes.

### Firmware versions (1.2.24 / 1.2.26 / 1.2.28 / newer)

- **Not found in any of the six sources.** No source mentions EKG Pro firmware numbers. The EKG+ projects never read firmware.
- The existing notes remain the only firmware-specific references.

### The "native Home Assistant integration" (source 3)

- It is (inferred, high confidence) **samwiseg0/ha-stagg-ekg-plus**: **EKG+ only, BLE**, GPL-3.0, HACS default list.
- "Native" means no bridge. It is **not heading into HA core** as far as the repo shows.
- It is **not usable for an EKG Pro**, and its README says so.

### Source 6 (Smarter)

- Not relevant. It is a different brand (Smarter iKettle 3.0), cloud-only, and the repo is archived.

### Other useful bits

- **UUID display gotcha:** Murp's "Pro-specific" BLE UUIDs (`B4DF5A1C-…-1A02`) are the provisioning service `021a9004-…` byte-reversed. If our tooling prints UUIDs little-endian, normalise them before matching.
- **Murp is probably bramboe.** The same sharetext link was posted under both names. Murp's 863026 #26 describes a CLI-based HACS add-on in testing, and his 653995 #20 points to bramboe's repo and calls it "fairly complete". If so, bramboe's code embodies that person's hardware findings (inference).
- **Licences:** levi is MIT, calvinmclean is MIT, tlyakhov has no licence file, samwiseg0 is GPL-3.0, kbirger is MIT. Only reuse code from the MIT repos. All of it is EKG+ code anyway.

### Disagreements with the existing notes

1. [TT] sample target `0x00C6`: `ble-and-staggassistant.md` says 99.0 °C. bramboe's encoding (and the new 653995 #7 sample) says 198 °F (≈ 92.2 °C). See above.
2. Byte 16: "checksum" (653995 #7) vs "counter/revision" (bramboe, [TT]). The existing notes are right; the forum claim is weaker.
3. "The Pro has no BLE, only Wi-Fi" (653995 #5) is wrong. The existing notes are right.
4. The existing note lists the 863026 posts but does not record Fellow's "no plans to add remote control" reply (#16). That is a missing fact rather than a conflict.
