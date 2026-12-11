# Security

## The kettle's security model

The EKG Pro trusts anyone who can reach it on the network:

- **No authentication** on any HTTP endpoint. Anyone on the same network can read its status, change
  its settings, start heating, and send console commands, including ones that drive the heating
  element directly, bypassing its safety logic.
- **Unauthenticated firmware upload.** The kettle serves a firmware upload page, and reports from
  other projects say it checks the image's format but not that it comes from Fellow.
- **Plain HTTP.** Nothing is encrypted.
- **Bluetooth** setup uses the standard ESP-IDF provisioning with a widely known default
  proof-of-possession, so anyone in Bluetooth range while the kettle is in setup mode can provision it.

None of this can be fixed from the outside. What you can do is limit who can reach it.

## Recommendations for owners

1. **Isolate the kettle.** Put it on a separate IoT or guest-style network that other devices, and
   especially visitors, can't reach. Many mesh routers have an "IoT network" setting.
2. **Turn on client isolation** for any guest network, so devices on it can't talk to each other.
3. **Don't forward any port** to the kettle from the internet.
4. **Reserve its IP address** in your router, so automations always reach the right device.
5. **Keep Wi-Fi off** on the kettle if you don't use remote features: it works fine without it.

Accessing someone else's kettle without permission is illegal in most countries, and it's a heating
appliance: don't.

## Reporting vulnerabilities

If you find a security problem **in this library**, please open a private advisory through GitHub
("Security" tab → "Report a vulnerability") rather than a public issue.

Problems **in the kettle itself** should go to Fellow (<https://fellowproducts.com>). This project
doesn't publish details of kettle vulnerabilities that aren't already public until Fellow has had a
reasonable time to respond.
