"""Live device table, alerts, marking, and correlation."""

from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import Any

from pooplesos.ble import BleObservation
from pooplesos.config import Settings
from pooplesos.correlation import correlate_sightings
from pooplesos.gps import GpsClient
from pooplesos.models import (
    CATEGORY_RANK,
    Device,
    HIDDEN_SSID,
    freq_to_channel,
    isoformat,
    normalize_mac,
    normalize_ssid,
    oui_prefix,
)
from pooplesos.oui import OuiLookup
from pooplesos.rssi import RssiTracker
from pooplesos.signatures import SignatureDB, classify_observation
from pooplesos.store import Store
from pooplesos.wifi import WifiObservation


class PatrolEngine:
    def __init__(self, settings: Settings, store: Store | None = None) -> None:
        self.settings = settings
        self.store = store or Store(settings.db_path)
        self.signatures = SignatureDB.load(settings.signatures_path)
        self.oui = OuiLookup(settings.oui_fallback_path)
        self.gps = GpsClient(settings.gpsd_host, settings.gpsd_port)
        self._lock = threading.RLock()
        self._devices: dict[str, Device] = {}
        self._rssi: dict[str, RssiTracker] = {}
        self._alerted: dict[str, float] = {}
        self.ble_enabled = settings.enable_ble_on_start
        self.audio_muted = self.store.get_setting("audio_muted", "0") == "1"
        self.last_refresh = isoformat()
        self.wifi_status: dict[str, Any] = {"status": "idle"}
        self.ble_status: dict[str, Any] = {"status": "stopped"}
        self.mode = "demo" if settings.demo_mode else "live"
        self.gps_fix = self.gps.read_fix()

    def observe_wifi(self, observation: WifiObservation) -> Device:
        ssid = normalize_ssid(observation.ssid)
        channel = observation.channel or freq_to_channel(observation.freq_mhz)
        return self._upsert(
            radio="wifi",
            mac=observation.mac,
            ssid=ssid,
            rssi=observation.rssi,
            freq_mhz=observation.freq_mhz,
            channel=channel,
            ble_name=None,
            extra={"frame_type": observation.frame_type, "hidden": ssid == HIDDEN_SSID},
        )

    def observe_ble(self, observation: BleObservation) -> Device:
        name = observation.name or HIDDEN_SSID
        return self._upsert(
            radio="ble",
            mac=observation.mac,
            ssid=name if observation.name else HIDDEN_SSID,
            rssi=observation.rssi,
            freq_mhz=2402,
            channel=37,
            ble_name=observation.name,
            extra={
                "company_id": observation.company_id,
                "service_uuids": observation.service_uuids,
                "service_data": observation.service_data,
                "manufacturer_hex": observation.manufacturer_hex,
            },
            company_id=observation.company_id,
            service_uuids=observation.service_uuids,
            service_data=observation.service_data,
        )

    def _upsert(
        self,
        *,
        radio: str,
        mac: str,
        ssid: str,
        rssi: int,
        freq_mhz: int | None,
        channel: int | None,
        ble_name: str | None,
        extra: dict[str, Any],
        company_id: int | None = None,
        service_uuids: list[str] | None = None,
        service_data: str | None = None,
    ) -> Device:
        mac_n = normalize_mac(mac)
        key = f"{radio}:{mac_n}"
        now = isoformat()
        watchlist = self.store.list_watchlist()
        ignore_list = self.store.list_ignore()
        classification = classify_observation(
            self.signatures,
            self.oui,
            radio=radio,
            mac=mac_n,
            ssid=ssid,
            ble_name=ble_name,
            company_id=company_id,
            service_uuids=service_uuids,
            service_data=service_data,
            watchlist=watchlist,
            ignore_list=ignore_list,
        )
        with self._lock:
            tracker = self._rssi.setdefault(key, RssiTracker())
            tracker.add(int(rssi))
            existing = self._devices.get(key)
            first_seen = existing.first_seen if existing else now
            frame_count = (existing.frame_count + 1) if existing else 1
            trend = tracker.trend()
            alert = self._should_alert(key, classification.category, int(rssi), classification.ignored)
            association = classification.association
            if ssid == HIDDEN_SSID and radio == "wifi":
                association = f"{association} · hidden SSID" if association else "Hidden SSID"
            device = Device(
                key=key,
                radio=radio,
                mac=mac_n,
                ssid=ssid,
                rssi=int(rssi),
                freq_mhz=freq_mhz,
                channel=channel,
                vendor=classification.vendor,
                category=classification.category,
                association=association,
                first_seen=first_seen,
                last_seen=now,
                hidden=ssid == HIDDEN_SSID,
                trend=trend,
                rssi_history=tracker.history(),
                ble_name=ble_name,
                ignored=classification.ignored,
                promoted=classification.promoted,
                alert=alert,
                frame_count=frame_count,
                extra=extra,
            )
            self._devices[key] = device
            self.last_refresh = now
            return device

    def _should_alert(self, key: str, category: str, rssi: int, ignored: bool) -> bool:
        if ignored or self.audio_muted:
            return False
        if category not in {"Priority", "Fleet"}:
            return False
        if rssi < self.settings.alert_rssi_threshold:
            return False
        now = datetime.now(timezone.utc).timestamp()
        last = self._alerted.get(key, 0.0)
        if now - last < 12.0:
            return False
        self._alerted[key] = now
        return True

    def expire_stale(self) -> None:
        cutoff = datetime.now(timezone.utc).timestamp() - self.settings.device_ttl_seconds
        with self._lock:
            stale = []
            for key, device in self._devices.items():
                try:
                    seen = datetime.fromisoformat(device.last_seen).timestamp()
                except ValueError:
                    continue
                if seen < cutoff:
                    stale.append(key)
            for key in stale:
                self._devices.pop(key, None)
                self._rssi.pop(key, None)

    def live_devices(self, include_ignored: bool = False) -> list[dict[str, Any]]:
        self.expire_stale()
        with self._lock:
            devices = [device.to_dict() for device in self._devices.values()]
        if not include_ignored:
            devices = [item for item in devices if not item.get("ignored")]
        devices.sort(
            key=lambda item: (
                CATEGORY_RANK.get(item["category"], 99),
                -int(item["rssi"]),
                item["mac"],
            )
        )
        return devices

    def mark_patrol(self, note: str | None = None) -> dict[str, Any]:
        devices = self.live_devices(include_ignored=False)
        self.gps_fix = self.gps.read_fix()
        sighting = self.store.save_sighting(
            devices,
            lat=self.gps_fix.lat,
            lon=self.gps_fix.lon,
            note=note or "MARK PATROL CAR",
        )
        sighting["correlations"] = self.correlations()
        return sighting

    def correlations(self) -> list[dict[str, Any]]:
        known = [
            prefix
            for prefix, rule in self.signatures.oui_rules.items()
            if rule.get("category") == "Priority" and len(prefix) == 8
        ]
        return correlate_sightings(
            self.store.all_sighting_devices(),
            min_sightings=self.settings.correlation_min_sightings,
            watchlist=self.store.list_watchlist(),
            ignore_list=self.store.list_ignore(),
            known_priority_ouis=known,
        )

    def promote(self, kind: str, value: str, note: str | None = None) -> dict[str, Any]:
        normalized = _normalize_list_value(kind, value)
        self.store.remove_ignore(kind, normalized)
        entry = self.store.add_watchlist(kind, normalized, note=note)
        self.reclassify_all()
        return entry

    def ignore(self, kind: str, value: str, note: str | None = None) -> dict[str, Any]:
        normalized = _normalize_list_value(kind, value)
        self.store.remove_watchlist(kind, normalized)
        entry = self.store.add_ignore(kind, normalized, note=note)
        self.reclassify_all()
        return entry

    def unignore(self, kind: str, value: str) -> None:
        self.store.remove_ignore(kind, _normalize_list_value(kind, value))
        self.reclassify_all()

    def unpromote(self, kind: str, value: str) -> None:
        self.store.remove_watchlist(kind, _normalize_list_value(kind, value))
        self.reclassify_all()

    def reclassify_all(self) -> None:
        with self._lock:
            snapshot = list(self._devices.values())
        for device in snapshot:
            if device.radio == "wifi":
                self.observe_wifi(
                    WifiObservation(
                        mac=device.mac,
                        ssid=device.ssid,
                        rssi=device.rssi,
                        freq_mhz=device.freq_mhz,
                        channel=device.channel,
                        frame_type=str(device.extra.get("frame_type") or "beacon"),
                        hidden=device.hidden,
                    )
                )
            else:
                self.observe_ble(
                    BleObservation(
                        mac=device.mac,
                        name=device.ble_name,
                        rssi=device.rssi,
                        company_id=device.extra.get("company_id"),
                        service_uuids=list(device.extra.get("service_uuids") or []),
                        service_data=device.extra.get("service_data"),
                    )
                )

    def set_ble(self, enabled: bool) -> None:
        self.ble_enabled = enabled
        if not enabled:
            with self._lock:
                for key in [item for item in self._devices if item.startswith("ble:")]:
                    self._devices.pop(key, None)
                    self._rssi.pop(key, None)

    def set_mute(self, muted: bool) -> None:
        self.audio_muted = muted
        self.store.set_setting("audio_muted", "1" if muted else "0")

    def state(self) -> dict[str, Any]:
        devices = self.live_devices()
        wifi_count = sum(1 for item in devices if item["radio"] == "wifi")
        ble_count = sum(1 for item in devices if item["radio"] == "ble")
        alerts = [item for item in devices if item.get("alert")]
        return {
            "mode": self.mode,
            "ble_enabled": self.ble_enabled,
            "audio_muted": self.audio_muted,
            "alert_rssi_threshold": self.settings.alert_rssi_threshold,
            "last_refresh": self.last_refresh,
            "wifi": self.wifi_status,
            "ble": self.ble_status,
            "gps": self.gps_fix.to_dict(),
            "counts": {
                "wifi": wifi_count,
                "ble": ble_count,
                "priority": sum(1 for item in devices if item["category"] == "Priority"),
                "fleet": sum(1 for item in devices if item["category"] == "Fleet"),
            },
            "devices": devices,
            "alerts": alerts,
            "sightings": self.store.list_sightings(limit=20),
            "correlations": self.correlations(),
            "watchlist": self.store.list_watchlist(),
            "ignore_list": self.store.list_ignore(),
        }


def _normalize_list_value(kind: str, value: str) -> str:
    kind = kind.lower()
    if kind == "mac":
        return normalize_mac(value)
    if kind == "oui":
        text = value.upper().replace("-", ":")
        if len(text) == 6 and ":" not in text:
            return ":".join(text[i : i + 2] for i in range(0, 6, 2))
        return oui_prefix(text) if text.count(":") >= 2 else text
    return value.strip()
