# Third-party notices

This library's code is written from scratch. Its understanding of the kettle's protocol, and the
test fixtures marked as such, come from the projects below, all published under the MIT licence.
Their copyright notices are reproduced as that licence requires.

| Project | What we learned from it | Copyright |
|---|---|---|
| [bramboe/stagg-ekg-plus-ha](https://github.com/bramboe/stagg-ekg-plus-ha) | The `/api` settings record and its change mask, write-then-read-back verification, firmware generations, a 1.2.26 settings sample used in our tests | Copyright (c) 2025 Bram Boersma (bramboe) |
| [fabiankirchen/staggassistant](https://github.com/fabiankirchen/staggassistant) | The `/temp` endpoint, the console command allowlist and blocklist, lifted-kettle `nan` handling, state names | Copyright (c) 2026 Fabian |
| [cermakjn/ha-fellow-stagg-ekg-pro](https://github.com/cermakjn/ha-fellow-stagg-ekg-pro) | The Bluetooth characteristics and settings record over BLE | Copyright (c) 2025 Levi McCallum |
| [tomtastic/homebridge-stagg-ekg-pro wiki](https://github.com/tomtastic/homebridge-stagg-ekg-pro/wiki) | Firmware analysis of 1.1.76 and 1.2.26, byte meanings, the GATT capture | MIT (tomtastic) |
| [Willmac16/homebridge-kettle](https://github.com/Willmac16/homebridge-kettle) (`ekg-pro-cli` branch) | The kettle's full console command list and `/cli` usage | MIT (Willmac16) |

Also credited: the contributors to the Home Assistant community thread
["BLE reverse engineering a Fellow Stagg EKG Pro kettle"](https://community.home-assistant.io/t/ble-reverse-engineering-a-fellow-stagg-ekg-pro-kettle/863026),
including Murp, Dvvarf, breiflabb and Willmac16. A second settings sample used in our tests was
posted in [thread 653995](https://community.home-assistant.io/t/fellow-stagg-ekg-pro-kettle-espressif-integration/653995).

## Fellow's trademarks and images

"Fellow", "Stagg" and "EKG" are trademarks of Fellow Industries, Inc. The kettle photo in
`assets/banner-dark.png`, `assets/banner-light.png` and `assets/social-preview.png` is Fellow's
product image, © Fellow Industries, Inc. They are used only to identify the kettle this library
works with, remain Fellow's property, and are not covered by this project's MIT licence. This
project is not affiliated with or endorsed by Fellow.

## MIT licence

The MIT licence text, which applies to each project above:

> Permission is hereby granted, free of charge, to any person obtaining a copy of this software and
> associated documentation files (the "Software"), to deal in the Software without restriction,
> including without limitation the rights to use, copy, modify, merge, publish, distribute,
> sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is
> furnished to do so, subject to the following conditions:
>
> The above copyright notice and this permission notice shall be included in all copies or
> substantial portions of the Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT
> NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
> NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM,
> DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT
> OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
