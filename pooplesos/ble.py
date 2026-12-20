"""Passive BLE scanner using the Raspberry Pi Bluetooth adapter.

Scanning is receive-only. If bleak or a Bluetooth adapter is missing, the
scanner degrades to an unavailable state and the rest of the app keeps running.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any, Callable

from pooplesos.models import normalize_mac

log = logging.getLogger("pooplesos.ble")


@dataclass
class BleObservation:
    mac: str
    name: str | None
    rssi: int
    company_id: int | None = None
    service_uuids: list[str] = field(default_factory=list)
    service_data: str | None = None
    manufacturer_hex: str | None = None


class BleScanner:
    def __init__(self, on_observation: Callable[[BleObservation], None]) -> None:
        self.on_observation = on_observation
        self._task: asyncio.Task[None] | None = None
        self._scanner: Any = None
        self.status = "stopped"
        self.last_error = ""
        self.adverts = 0
        self.available = True

    def snapshot_status(self) -> dict[str, object]:
        return {
            "status": self.status,
            "available": self.available,
            "adverts": self.adverts,
            "error": self.last_error,
        }

    async def start(self) -> None:
        if self._task and not self._task.done():
            return
        self._task = asyncio.create_task(self._run(), name="ble-scanner")

    async def stop(self) -> None:
        if self._scanner is not None:
            try:
                await self._scanner.stop()
            except Exception as exc:  # pragma: no cover - hardware dependent
                log.debug("BLE stop: %s", exc)
            self._scanner = None
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass
            self._task = None
        if self.status != "unavailable":
            self.status = "stopped"

    async def _run(self) -> None:
        try:
            from bleak import BleakScanner
        except ImportError:
            self.available = False
            self.status = "unavailable"
            self.last_error = "bleak is not installed"
            return

        def _callback(device: Any, advertisement: Any) -> None:
            observation = observation_from_advert(device, advertisement)
            if observation is None:
                return
            self.adverts += 1
            try:
                self.on_observation(observation)
            except Exception:
                log.exception("BLE observation handler failed")

        try:
            # Passive mode never sends SCAN_REQ. Fall back to default scan only
            # if the backend rejects the passive keyword.
            try:
                self._scanner = BleakScanner(detection_callback=_callback, scanning_mode="passive")
            except TypeError:
                self._scanner = BleakScanner(detection_callback=_callback)
            await self._scanner.start()
            self.status = "scanning"
            self.last_error = ""
            self.available = True
            while True:
                await asyncio.sleep(1.0)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self.available = False
            self.status = "unavailable"
            self.last_error = str(exc)
            log.warning("BLE scanner unavailable: %s", exc)


def observation_from_advert(device: Any, advertisement: Any) -> BleObservation | None:
    mac = normalize_mac(getattr(device, "address", None) or getattr(advertisement, "address", None))
    if not mac:
        return None
    rssi = getattr(advertisement, "rssi", None)
    if rssi is None:
        rssi = getattr(device, "rssi", -100)
    name = getattr(advertisement, "local_name", None) or getattr(device, "name", None)
    manufacturer = getattr(advertisement, "manufacturer_data", None) or {}
    company_id = None
    manufacturer_hex = None
    if manufacturer:
        company_id = next(iter(manufacturer.keys()))
        raw = manufacturer[company_id]
        manufacturer_hex = raw.hex() if isinstance(raw, (bytes, bytearray)) else str(raw)
    service_uuids = [str(item) for item in (getattr(advertisement, "service_uuids", None) or [])]
    service_data_map = getattr(advertisement, "service_data", None) or {}
    service_chunks: list[str] = []
    for uuid, payload in service_data_map.items():
        service_uuids.append(str(uuid))
        if isinstance(payload, (bytes, bytearray)):
            service_chunks.append(payload.decode("utf-8", errors="ignore"))
            service_chunks.append(payload.hex())
        else:
            service_chunks.append(str(payload))
    return BleObservation(
        mac=mac,
        name=name,
        rssi=int(rssi if rssi is not None else -100),
        company_id=int(company_id) if company_id is not None else None,
        service_uuids=service_uuids,
        service_data=" ".join(service_chunks) if service_chunks else None,
        manufacturer_hex=manufacturer_hex,
    )
