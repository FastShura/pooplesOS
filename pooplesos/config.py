"""Runtime configuration for pooplesOS."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
PACKAGE_DIR = Path(__file__).resolve().parent
DATA_DIR = PACKAGE_DIR / "data"
STATIC_DIR = ROOT / "static"
DEFAULT_DB = ROOT / "data" / "pooplesos.db"


def _env_flag(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def has_wireless_interface() -> bool:
    net = Path("/sys/class/net")
    if not net.exists():
        return False
    for iface in net.iterdir():
        if (iface / "wireless").exists() or (iface / "phy80211").exists():
            return True
    return False


def default_demo_mode() -> bool:
    """Use simulated radios when no monitor-mode hardware is present."""
    if os.environ.get("DEMO_MODE") is not None:
        return _env_flag("DEMO_MODE")
    if _env_flag("LIVE_MODE"):
        return False
    return not has_wireless_interface()


@dataclass
class Settings:
    demo_mode: bool = False
    wifi_iface: str | None = None
    host: str = "0.0.0.0"
    port: int = 8080
    db_path: Path = field(default_factory=lambda: DEFAULT_DB)
    signatures_path: Path = field(default_factory=lambda: DATA_DIR / "signatures.json")
    oui_fallback_path: Path = field(default_factory=lambda: DATA_DIR / "oui_fallback.json")
    alert_rssi_threshold: int = -70
    device_ttl_seconds: float = 45.0
    hop_dwell_seconds: float = 0.22
    correlation_min_sightings: int = 2
    enable_wifi: bool = True
    enable_ble_on_start: bool = False
    gpsd_host: str = "127.0.0.1"
    gpsd_port: int = 2947

    @classmethod
    def from_env(cls, **overrides: object) -> "Settings":
        settings = cls(
            demo_mode=default_demo_mode(),
            wifi_iface=os.environ.get("WIFI_IFACE") or None,
            host=os.environ.get("POOPLES_HOST", "0.0.0.0"),
            port=int(os.environ.get("POOPLES_PORT") or os.environ.get("PORT") or "8080"),
            db_path=Path(os.environ.get("POOPLES_DB", str(DEFAULT_DB))),
            alert_rssi_threshold=int(os.environ.get("ALERT_RSSI_THRESHOLD", "-70")),
            enable_ble_on_start=_env_flag("BLE_ON_START"),
        )
        for key, value in overrides.items():
            if value is None or not hasattr(settings, key):
                continue
            if key in {"db_path", "signatures_path", "oui_fallback_path"}:
                value = Path(value)
            setattr(settings, key, value)
        return settings
