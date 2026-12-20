"""Realistic simulated patrol, fleet, hidden 5 GHz, and BLE devices."""

from __future__ import annotations

import math
import time
from typing import Any

from pooplesos.ble import BleObservation
from pooplesos.wifi import WifiObservation


DEMO_WIFI: list[dict[str, Any]] = [
    {
        "mac": "00:1D:96:4A:11:20",
        "ssid": "<hidden>",
        "freq_mhz": 5180,
        "base": -78,
        "amp": 22,
        "phase": 0.0,
        "speed": 0.18,
        "frame_type": "beacon",
    },
    {
        "mac": "00:04:7D:19:80:02",
        "ssid": "MDT-UNIT-14",
        "freq_mhz": 2437,
        "base": -74,
        "amp": 18,
        "phase": 0.4,
        "speed": 0.16,
        "frame_type": "probe_response",
    },
    {
        "mac": "4C:36:4E:22:10:09",
        "ssid": "TOUGHBOOK-07",
        "freq_mhz": 5745,
        "base": -80,
        "amp": 16,
        "phase": 0.2,
        "speed": 0.17,
        "frame_type": "beacon",
    },
    {
        "mac": "00:30:44:AA:10:01",
        "ssid": "CP-FLEET-12",
        "freq_mhz": 2462,
        "base": -66,
        "amp": 6,
        "phase": 1.2,
        "speed": 0.05,
        "frame_type": "beacon",
    },
    {
        "mac": "00:A0:D5:77:21:90",
        "ssid": "AIRLINK-RV",
        "freq_mhz": 5200,
        "base": -70,
        "amp": 8,
        "phase": 2.0,
        "speed": 0.07,
        "frame_type": "beacon",
    },
    {
        "mac": "10:56:CA:01:02:03",
        "ssid": "PEPWAVE-TRANSIT",
        "freq_mhz": 5220,
        "base": -72,
        "amp": 5,
        "phase": 0.8,
        "speed": 0.04,
        "frame_type": "beacon",
    },
    {
        "mac": "00:14:6C:55:01:99",
        "ssid": "NETGEAR-HOME",
        "freq_mhz": 2412,
        "base": -58,
        "amp": 2,
        "phase": 0.0,
        "speed": 0.02,
        "frame_type": "beacon",
    },
    {
        "mac": "00:1D:0F:88:12:34",
        "ssid": "TP-LINK_2.4G",
        "freq_mhz": 2437,
        "base": -63,
        "amp": 2,
        "phase": 1.0,
        "speed": 0.02,
        "frame_type": "beacon",
    },
    {
        "mac": "00:18:0A:10:20:30",
        "ssid": "Starbucks WiFi",
        "freq_mhz": 5180,
        "base": -61,
        "amp": 3,
        "phase": 2.4,
        "speed": 0.03,
        "frame_type": "beacon",
    },
    {
        "mac": "3C:5A:B4:09:08:07",
        "ssid": "",
        "freq_mhz": 5745,
        "base": -69,
        "amp": 3,
        "phase": 1.7,
        "speed": 0.03,
        "frame_type": "beacon",
    },
    {
        "mac": "00:25:DF:10:20:30",
        "ssid": "AXON-DOCK",
        "freq_mhz": 2412,
        "base": -82,
        "amp": 20,
        "phase": 0.1,
        "speed": 0.18,
        "frame_type": "probe_request",
    },
    {
        "mac": "A4:C3:F0:12:34:56",
        "ssid": "GETAC-MDT",
        "freq_mhz": 2462,
        "base": -77,
        "amp": 15,
        "phase": 0.3,
        "speed": 0.15,
        "frame_type": "beacon",
    },
]

DEMO_BLE: list[dict[str, Any]] = [
    {
        "mac": "00:25:DF:90:01:02",
        "name": "BWCDEVICE",
        "base": -84,
        "amp": 24,
        "phase": 0.15,
        "speed": 0.18,
        "company_id": 0x034D,
        "service_uuids": ["0000fe6b-0000-1000-8000-00805f9b34fb"],
        "service_data": "BWCDEVICE",
    },
    {
        "mac": "00:25:DF:90:01:03",
        "name": "AXON-SIGNAL",
        "base": -86,
        "amp": 22,
        "phase": 0.2,
        "speed": 0.18,
        "company_id": 0x034D,
        "service_uuids": ["fc81"],
        "service_data": "BWCDEVICE",
    },
    {
        "mac": "00:1D:96:BE:00:11",
        "name": "WatchGuard-VISTA",
        "base": -80,
        "amp": 18,
        "phase": 0.25,
        "speed": 0.16,
        "company_id": None,
        "service_uuids": [],
        "service_data": None,
    },
    {
        "mac": "C0:FF:EE:12:34:56",
        "name": "Tile",
        "base": -71,
        "amp": 3,
        "phase": 1.1,
        "speed": 0.04,
        "company_id": None,
        "service_uuids": [],
        "service_data": None,
    },
]


def _rssi(profile: dict[str, Any], now: float) -> int:
    wave = math.sin(now * profile["speed"] + profile["phase"])
    value = int(round(profile["base"] + profile["amp"] * wave))
    return max(-95, min(-35, value))


class DemoFeed:
    def __init__(self) -> None:
        self.started = time.monotonic()

    def wifi_observations(self) -> list[WifiObservation]:
        now = time.monotonic() - self.started
        observations = []
        for profile in DEMO_WIFI:
            ssid = profile["ssid"]
            hidden = ssid in {"", "<hidden>"}
            observations.append(
                WifiObservation(
                    mac=profile["mac"],
                    ssid="<hidden>" if hidden else ssid,
                    rssi=_rssi(profile, now),
                    freq_mhz=profile["freq_mhz"],
                    channel=None,
                    frame_type=profile["frame_type"],
                    hidden=hidden,
                )
            )
        return observations

    def ble_observations(self) -> list[BleObservation]:
        now = time.monotonic() - self.started
        observations = []
        for profile in DEMO_BLE:
            observations.append(
                BleObservation(
                    mac=profile["mac"],
                    name=profile["name"],
                    rssi=_rssi(profile, now),
                    company_id=profile["company_id"],
                    service_uuids=list(profile["service_uuids"]),
                    service_data=profile["service_data"],
                )
            )
        return observations
