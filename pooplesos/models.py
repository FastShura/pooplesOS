"""Shared data models."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


CATEGORIES = ("Priority", "Fleet", "Commercial", "Residential", "Wi-Fi only")
CATEGORY_RANK = {name: index for index, name in enumerate(CATEGORIES)}
HIDDEN_SSID = "<hidden>"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def isoformat(ts: datetime | None = None) -> str:
    value = ts or utc_now()
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def normalize_mac(mac: str | None) -> str:
    if not mac:
        return ""
    hex_only = "".join(ch for ch in mac.upper() if ch in "0123456789ABCDEF")
    if len(hex_only) != 12:
        return mac.upper()
    return ":".join(hex_only[i : i + 2] for i in range(0, 12, 2))


def oui_prefix(mac: str | None) -> str:
    normalized = normalize_mac(mac)
    parts = normalized.split(":")
    if len(parts) < 3:
        return ""
    return ":".join(parts[:3])


def is_locally_administered(mac: str | None) -> bool:
    normalized = normalize_mac(mac)
    if len(normalized) < 2:
        return False
    try:
        first = int(normalized.split(":")[0], 16)
    except ValueError:
        return False
    return bool(first & 0b00000010)


def normalize_ssid(raw: str | bytes | None) -> str:
    """Return a display SSID, flagging empty/null/whitespace-only values as hidden."""
    if raw is None:
        return HIDDEN_SSID
    if isinstance(raw, bytes):
        if len(raw) == 0 or all(byte == 0 for byte in raw):
            return HIDDEN_SSID
        text = raw.decode("utf-8", errors="replace")
    else:
        text = str(raw)
    cleaned = text.replace("\x00", "").strip()
    if not cleaned:
        return HIDDEN_SSID
    return cleaned


def freq_to_channel(freq_mhz: int | None) -> int | None:
    if not freq_mhz:
        return None
    if freq_mhz == 2484:
        return 14
    if 2412 <= freq_mhz <= 2472:
        return (freq_mhz - 2407) // 5
    if 5000 <= freq_mhz <= 5900:
        return (freq_mhz - 5000) // 5
    if 5955 <= freq_mhz <= 7115:
        return (freq_mhz - 5950) // 5
    return None


def channel_to_freq(channel: int, band: str = "auto") -> int:
    if band == "2.4" or (band == "auto" and 1 <= channel <= 14):
        if channel == 14:
            return 2484
        return 2407 + channel * 5
    return 5000 + channel * 5


@dataclass
class Device:
    key: str
    radio: str
    mac: str
    ssid: str
    rssi: int
    freq_mhz: int | None
    channel: int | None
    vendor: str
    category: str
    association: str
    first_seen: str
    last_seen: str
    hidden: bool = False
    trend: str = "pacing"
    rssi_history: list[int] = field(default_factory=list)
    ble_name: str | None = None
    ignored: bool = False
    promoted: bool = False
    alert: bool = False
    frame_count: int = 1
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["rssi_history"] = list(self.rssi_history[-24:])
        return payload


@dataclass
class GpsFix:
    lat: float | None = None
    lon: float | None = None
    alt: float | None = None
    speed: float | None = None
    timestamp: str | None = None
    available: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
