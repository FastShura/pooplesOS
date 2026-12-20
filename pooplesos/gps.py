"""Optional gpsd client. Missing GPS never blocks scanning."""

from __future__ import annotations

import json
import socket
from typing import Any

from pooplesos.models import GpsFix, isoformat


class GpsClient:
    def __init__(self, host: str = "127.0.0.1", port: int = 2947, timeout: float = 0.4) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout

    def read_fix(self) -> GpsFix:
        try:
            with socket.create_connection((self.host, self.port), timeout=self.timeout) as sock:
                sock.settimeout(self.timeout)
                sock.sendall(b'?WATCH={"enable":true,"json":true}\n')
                buf = b""
                for _ in range(12):
                    chunk = sock.recv(4096)
                    if not chunk:
                        break
                    buf += chunk
                    for line in buf.splitlines():
                        fix = _parse_tpv(line)
                        if fix is not None:
                            return fix
        except OSError:
            return GpsFix(available=False)
        return GpsFix(available=False)


def _parse_tpv(line: bytes) -> GpsFix | None:
    try:
        payload: dict[str, Any] = json.loads(line.decode("utf-8", errors="replace"))
    except json.JSONDecodeError:
        return None
    if payload.get("class") != "TPV":
        return None
    lat = payload.get("lat")
    lon = payload.get("lon")
    if lat is None or lon is None:
        return GpsFix(available=True, timestamp=isoformat())
    return GpsFix(
        lat=float(lat),
        lon=float(lon),
        alt=float(payload["alt"]) if payload.get("alt") is not None else None,
        speed=float(payload["speed"]) if payload.get("speed") is not None else None,
        timestamp=isoformat(),
        available=True,
    )
