"""Passive 802.11 monitor-mode scanner and channel hopper.

This module never transmits, associates, or decrypts. It only listens for
beacon, probe-response, and probe-request management frames.
"""

from __future__ import annotations

import logging
import socket
import struct
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from pooplesos.models import channel_to_freq, freq_to_channel, normalize_mac, normalize_ssid

log = logging.getLogger("pooplesos.wifi")

CHANNELS_24 = [1, 6, 11, 2, 7, 3, 8, 4, 9, 5, 10, 12, 13]
CHANNELS_5 = [
    36, 40, 44, 48, 149, 153, 157, 161, 165,
    52, 56, 60, 64, 100, 104, 108, 112, 116, 120, 124, 128, 132, 136, 140, 144,
]


@dataclass
class WifiObservation:
    mac: str
    ssid: str
    rssi: int
    freq_mhz: int | None
    channel: int | None
    frame_type: str
    hidden: bool


def hop_plan() -> list[int]:
    """Interleave 2.4 GHz and 5 GHz channels so both bands are visited often."""
    plan: list[int] = []
    i24 = i5 = 0
    while i24 < len(CHANNELS_24) or i5 < len(CHANNELS_5):
        if i24 < len(CHANNELS_24):
            plan.append(CHANNELS_24[i24])
            i24 += 1
        if i5 < len(CHANNELS_5):
            plan.append(CHANNELS_5[i5])
            i5 += 1
        if i5 < len(CHANNELS_5):
            plan.append(CHANNELS_5[i5])
            i5 += 1
    return plan


def list_wireless_interfaces() -> list[str]:
    net = Path("/sys/class/net")
    if not net.exists():
        return []
    found = []
    for iface in sorted(net.iterdir()):
        if (iface / "wireless").exists() or (iface / "phy80211").exists():
            found.append(iface.name)
    return found


def detect_monitor_interface(preferred: str | None = None) -> str | None:
    ifaces = list_wireless_interfaces()
    if preferred:
        if preferred in ifaces or Path(f"/sys/class/net/{preferred}").exists():
            return preferred
        return preferred
    usb_like = []
    onboard = []
    for name in ifaces:
        driver = _driver_name(name)
        if driver and any(token in driver for token in ("mt76", "rtw", "ath9k_htc", "rtl88")):
            usb_like.append(name)
        elif name != "wlan0":
            usb_like.append(name)
        else:
            onboard.append(name)
    if usb_like:
        return usb_like[0]
    if onboard:
        return onboard[0]
    return ifaces[0] if ifaces else None


def _driver_name(iface: str) -> str:
    driver = Path(f"/sys/class/net/{iface}/device/driver")
    try:
        return driver.resolve().name
    except OSError:
        return ""


def _run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, check=False, capture_output=True, text=True)


def enable_monitor_mode(iface: str) -> tuple[bool, str]:
    """Put the interface into monitor mode. Receive-only; no injection."""
    _run(["ip", "link", "set", iface, "down"])
    result = _run(["iw", "dev", iface, "set", "type", "monitor"])
    if result.returncode != 0:
        # Some drivers expose a dedicated monitor vif; try iwconfig as fallback.
        fallback = _run(["iwconfig", iface, "mode", "monitor"])
        if fallback.returncode != 0:
            _run(["ip", "link", "set", iface, "up"])
            message = (result.stderr or fallback.stderr or "failed to enable monitor mode").strip()
            return False, message
    up = _run(["ip", "link", "set", iface, "up"])
    if up.returncode != 0:
        return False, (up.stderr or "failed to bring interface up").strip()
    return True, f"{iface} monitor mode enabled"


def set_channel(iface: str, channel: int) -> bool:
    freq = channel_to_freq(channel)
    result = _run(["iw", "dev", iface, "set", "freq", str(freq)])
    if result.returncode == 0:
        return True
    result = _run(["iw", "dev", iface, "set", "channel", str(channel)])
    return result.returncode == 0


def parse_radiotap(packet: bytes) -> tuple[int, dict[str, int | None]]:
    if len(packet) < 8:
        raise ValueError("short radiotap")
    version, _pad, length = struct.unpack_from("<BBH", packet, 0)
    if version != 0 or length < 8 or length > len(packet):
        raise ValueError("invalid radiotap")
    present_words = []
    offset = 4
    while True:
        if offset + 4 > length:
            raise ValueError("truncated radiotap present")
        present = struct.unpack_from("<I", packet, offset)[0]
        present_words.append(present)
        offset += 4
        if not (present & (1 << 31)):
            break
    fields: dict[str, int | None] = {"rssi": None, "freq_mhz": None}
    present = present_words[0]

    def align(boundary: int) -> None:
        nonlocal offset
        offset = (offset + (boundary - 1)) & ~(boundary - 1)

    if present & (1 << 0):  # TSFT
        align(8)
        offset += 8
    if present & (1 << 1):  # Flags
        offset += 1
    if present & (1 << 2):  # Rate
        offset += 1
    if present & (1 << 3):  # Channel
        align(2)
        if offset + 4 <= length:
            freq, _flags = struct.unpack_from("<HH", packet, offset)
            fields["freq_mhz"] = int(freq)
        offset += 4
    if present & (1 << 4):  # FHSS
        align(2)
        offset += 2
    if present & (1 << 5):  # dBm antenna signal
        if offset < length:
            fields["rssi"] = struct.unpack_from("<b", packet, offset)[0]
        offset += 1
    return length, fields


def parse_management_frame(frame: bytes, radio_meta: dict[str, int | None]) -> WifiObservation | None:
    if len(frame) < 24:
        return None
    fc = struct.unpack_from("<H", frame, 0)[0]
    ftype = (fc >> 2) & 0b11
    subtype = (fc >> 4) & 0b1111
    if ftype != 0:
        return None
    if subtype not in {4, 5, 8}:  # probe req, probe resp, beacon
        return None
    addr2 = normalize_mac(frame[10:16].hex())
    addr3 = normalize_mac(frame[16:22].hex())
    if subtype == 4:
        mac = addr2
        tags_at = 24
        frame_type = "probe_request"
    else:
        mac = addr3 or addr2
        tags_at = 36  # 24-byte header + 12-byte fixed beacon/probe body
        frame_type = "beacon" if subtype == 8 else "probe_response"
    ssid_raw = _extract_ssid(frame[tags_at:])
    ssid = normalize_ssid(ssid_raw)
    rssi = radio_meta.get("rssi")
    freq = radio_meta.get("freq_mhz")
    return WifiObservation(
        mac=mac,
        ssid=ssid,
        rssi=int(rssi) if rssi is not None else -100,
        freq_mhz=int(freq) if freq else None,
        channel=freq_to_channel(int(freq) if freq else None),
        frame_type=frame_type,
        hidden=ssid == "<hidden>",
    )


def parse_packet(packet: bytes) -> WifiObservation | None:
    try:
        rt_len, meta = parse_radiotap(packet)
    except ValueError:
        return None
    return parse_management_frame(packet[rt_len:], meta)


def _extract_ssid(tags: bytes) -> bytes | None:
    offset = 0
    while offset + 2 <= len(tags):
        tag = tags[offset]
        length = tags[offset + 1]
        offset += 2
        if offset + length > len(tags):
            break
        if tag == 0:
            return tags[offset : offset + length]
        offset += length
    return None


class WifiScanner:
    def __init__(
        self,
        iface: str | None,
        on_observation: Callable[[WifiObservation], None],
        dwell: float = 0.22,
    ) -> None:
        self.iface = iface
        self.on_observation = on_observation
        self.dwell = dwell
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.status = "idle"
        self.last_error = ""
        self.current_channel: int | None = None
        self.frames = 0

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="wifi-scanner", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2.0)

    def snapshot_status(self) -> dict[str, object]:
        return {
            "status": self.status,
            "iface": self.iface,
            "channel": self.current_channel,
            "frames": self.frames,
            "error": self.last_error,
        }

    def _run(self) -> None:
        iface = detect_monitor_interface(self.iface)
        self.iface = iface
        if not iface:
            self.status = "unavailable"
            self.last_error = "No wireless interface found"
            log.warning(self.last_error)
            return
        ok, message = enable_monitor_mode(iface)
        if not ok:
            self.status = "error"
            self.last_error = message
            log.error("Monitor mode failed on %s: %s", iface, message)
            return
        try:
            sock = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.ntohs(0x0003))
            sock.bind((iface, 0))
            sock.settimeout(0.2)
        except OSError as exc:
            self.status = "error"
            self.last_error = f"Raw capture failed: {exc}"
            log.error(self.last_error)
            return
        self.status = "scanning"
        self.last_error = ""
        plan = hop_plan()
        index = 0
        last_hop = 0.0
        try:
            while not self._stop.is_set():
                now = time.monotonic()
                if now - last_hop >= self.dwell:
                    channel = plan[index % len(plan)]
                    set_channel(iface, channel)
                    self.current_channel = channel
                    index += 1
                    last_hop = now
                try:
                    packet = sock.recv(4096)
                except socket.timeout:
                    continue
                except OSError as exc:
                    self.last_error = str(exc)
                    break
                observation = parse_packet(packet)
                if observation is None:
                    continue
                if observation.freq_mhz is None and self.current_channel:
                    observation.freq_mhz = channel_to_freq(self.current_channel)
                    observation.channel = self.current_channel
                self.frames += 1
                try:
                    self.on_observation(observation)
                except Exception:
                    log.exception("Wi-Fi observation handler failed")
        finally:
            sock.close()
            if self.status == "scanning":
                self.status = "stopped"


def craft_beacon_packet(
    *,
    bssid: str,
    ssid: bytes | None,
    rssi: int = -60,
    freq_mhz: int = 5180,
) -> bytes:
    """Build a radiotap + beacon frame for tests and fixtures."""
    radiotap = _craft_radiotap(rssi=rssi, freq_mhz=freq_mhz)
    mac = bytes(int(part, 16) for part in bssid.split(":"))
    header = struct.pack(
        "<HH6s6s6sH",
        0x0080,  # beacon
        0,
        b"\xff\xff\xff\xff\xff\xff",
        mac,
        mac,
        0,
    )
    fixed = b"\x00" * 8 + struct.pack("<HH", 100, 0x0411)
    if ssid is None:
        tags = b"\x00\x00"
    else:
        tags = bytes([0, len(ssid)]) + ssid
    return radiotap + header + fixed + tags


def _craft_radiotap(*, rssi: int, freq_mhz: int) -> bytes:
    # present: flags, channel, antenna signal
    present = (1 << 1) | (1 << 3) | (1 << 5)
    body = struct.pack("<BBH I", 0, 0, 0, present)
    # length patched later
    payload = body
    payload += struct.pack("<B", 0)  # flags
    if len(payload) % 2:
        payload += b"\x00"
    payload += struct.pack("<HH", freq_mhz, 0x00A0)
    payload += struct.pack("<b", rssi)
    length = len(payload)
    return payload[:2] + struct.pack("<H", length) + payload[4:]
