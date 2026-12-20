# pooplesOS

Passive dual-band Wi-Fi and BLE patrol-vehicle detector for a **Raspberry Pi 4**, **Alfa AWUS036ACM** (MediaTek MT7612U, 2.4/5 GHz monitor mode), and a **Waveshare 5-inch 800×480** capacitive touchscreen.

The radio stack is **listen-only**. pooplesOS never transmits, associates, injects frames, or decrypts traffic. The radar is an RSSI visualization, not a location fix.

## What you get

- Dual-band channel hopper that captures 802.11 beacons and probes (SSID, BSSID, RSSI, frequency, channel, vendor, first/last seen). Empty or null SSIDs are shown as `<hidden>`.
- Optional passive BLE scan on the Pi 4 Bluetooth 5.0 adapter, with a live **START BLE / STOP BLE** toggle. Axon / bodycam signatures are flagged when present.
- Curated JSON signature database with five categories: **Priority**, **Fleet**, **Commercial**, **Residential**, and **Wi-Fi only**.
- Rolling RSSI trend (`approaching` / `pacing` / `receding`) and a mutable audio alert for Priority or Fleet signals.
- One-tap **MARK PATROL CAR** snapshots, SQLite history, and a correlation engine that surfaces repeating MACs, OUI prefixes, and SSIDs.
- Dark 800×480 kiosk UI plus a phone-friendly layout.
- `--demo` mode so you can try the full workflow before any radio hardware is plugged in.

## 1. Flash Raspberry Pi OS

1. Install [Raspberry Pi Imager](https://www.raspberrypi.com/software/).
2. Choose **Raspberry Pi OS (64-bit)** with desktop. The desktop image is the easiest path for the Waveshare kiosk.
3. In Imager settings, set hostname, user, Wi-Fi (for setup only), and enable SSH if you want remote access.
4. Flash a microSD card, insert it into the Pi 4, and boot.

The onboard Pi Wi-Fi can stay available for setup. Live scanning uses the Alfa USB adapter so the detector can hop 2.4 GHz and 5 GHz in monitor mode.

## 2. Plug in the hardware

1. Connect the Waveshare 5-inch 800×480 display and set it as the primary screen. Many HDMI versions of this panel work at 800×480 once the Pi detects the EDID; if the image is wrong, follow the Waveshare wiki for your exact SKU.
2. Plug the **Alfa AWUS036ACM** into a USB 3 port on the Pi 4.
3. Optional: plug in a USB GPS that `gpsd` can read. Marks then store latitude and longitude.
4. Confirm the Alfa appears:

```bash
iw dev
lsusb
```

You should see a MediaTek / MT7612U device and usually a second interface such as `wlan1`. The installer auto-detects `mt76` drivers and prefers that adapter over onboard `wlan0`.

## 3. Install pooplesOS

Clone or copy this repository onto the Pi, then:

```bash
cd pooplesOS
sudo bash scripts/install_pi.sh
```

The installer:

- installs Python, `iw`, Bluetooth, `gpsd`, IEEE OUI data, and Chromium
- copies the app to `/opt/pooplesOS`
- creates a virtualenv and installs Python dependencies
- enables monitor mode on the detected Alfa interface
- installs a `pooplesos` systemd service
- starts Chromium in kiosk mode on boot

After install, open:

- on the Pi: [http://127.0.0.1:8080](http://127.0.0.1:8080)
- on your phone (same network): `http://<pi-ip>:8080`

If the Alfa enumerates as something other than `wlan1`:

```bash
sudo WIFI_IFACE=wlan2 bash scripts/install_pi.sh
```

or edit `WIFI_IFACE` in `/etc/systemd/system/pooplesos.service`.

## 4. Try demo mode first

Demo mode streams realistic simulated patrol, fleet, hidden 5 GHz, residential, commercial, and BLE devices. Use it to learn the UI, alerts, **MARK PATROL CAR**, correlation, Promote, and Ignore without radios.

On a laptop or on the Pi:

```bash
python3 -m pip install -r requirements.txt
python3 -m pooplesos --demo
```

or:

```bash
DEMO_MODE=1 python3 -m pooplesos
```

Then open [http://127.0.0.1:8080](http://127.0.0.1:8080).

Suggested demo walkthrough:

1. Watch the cyan radar fill with color-coded dots. Closer to the center means stronger RSSI, not a map position.
2. Tap **START BLE** and confirm Axon-style BLE cards appear in magenta.
3. Tap **MARK PATROL CAR** twice as the simulated patrol RSSI changes.
4. Open **Marked Sightings & Correlations**. Repeating MACs / OUIs / SSIDs show **Promote to Priority** and **Ignore**.
5. Use **MUTE ALERTS** if the Priority/Fleet beep is too chatty.

## 5. Live passive scanning

```bash
sudo python3 -m pooplesos --iface wlan1
```

Useful environment variables:

| Variable | Meaning |
| --- | --- |
| `DEMO_MODE=1` | Simulated devices |
| `WIFI_IFACE=wlan1` | Monitor-mode interface |
| `POOPLES_PORT=8080` | HTTP port |
| `POOPLES_DB=data/pooplesos.db` | SQLite path |
| `ALERT_RSSI_THRESHOLD=-70` | Alert when Priority/Fleet RSSI is this strong or stronger |
| `BLE_ON_START=1` | Start BLE scanning immediately |

Live mode needs permission to set monitor mode and open a raw packet socket, so run it with `sudo` or via the systemd service.

## Using the dash UI

- **Live Radar** — RADAR scope, category legend, and device cards with Promote / Ignore.
- **Marked Sightings & Correlations** — saved marks and repeating identifiers.
- **Watchlist / Ignore** — promoted Priority signatures and suppressed false positives.
- **MARK PATROL CAR** — snapshot every live Wi-Fi and BLE signal, plus GPS if `gpsd` has a fix.
- **START BLE / STOP BLE** — Pi Bluetooth scan. If no adapter is present, the rest of the app keeps running.
- Hidden SSIDs are highlighted in red/magenta as `<hidden>`.

Promote writes a permanent watchlist entry (`mac`, `oui`, or `ssid`) and classifies matches as Priority. Ignore permanently suppresses that identifier from the live radar and from correlations.

## Signature database

Edit [`pooplesos/data/signatures.json`](pooplesos/data/signatures.json) to add OUI prefixes, SSID regexes, or BLE patterns. Notes in that file call out common mix-ups:

- **WatchGuard Video** (`00:1D:96`) is in-car camera gear. **WatchGuard Technologies** firewalls are a different vendor.
- **Axon Enterprise / TASER** (`00:25:DF`) is not Axon Networks or Axon Digital Design.
- Getac, Stalker, Whelen, and many Toughbooks are matched primarily by SSID / BLE name because those products often ship with third-party Wi-Fi chips.

Vendor names for unknown MACs come from the system IEEE OUI table (`ieee-data`) with a bundled fallback.

## Tests

```bash
python3 -m pip install -r requirements.txt
python3 -m pytest -q
```

The suite covers OUI/SSID classification, `<hidden>` SSID handling, RSSI trend logic, mark snapshots, cross-sighting correlation, watchlist promotion, ignore filtering, demo streaming, and API/WebSocket endpoints.

## Project layout

```
pooplesos/          backend package (scanner, BLE, signatures, API)
static/             zero-build kiosk UI
scripts/            Pi installer, monitor-mode helper, kiosk launcher
systemd/            boot services
tests/              pytest suite
```

## Safety and legality

Use this only where passive reception of beacon, probe, and BLE advertisement frames is legal. pooplesOS does not join networks, crack keys, or transmit. Treat MAC addresses as sensitive operational data and follow local law.
