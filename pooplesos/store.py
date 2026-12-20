"""SQLite persistence for sightings, watchlist, ignore list, and settings."""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any

from pooplesos.models import isoformat


SCHEMA = """
CREATE TABLE IF NOT EXISTS sightings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    lat REAL,
    lon REAL,
    note TEXT,
    device_count INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS sighting_devices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sighting_id INTEGER NOT NULL,
    radio TEXT NOT NULL,
    mac TEXT NOT NULL,
    ssid TEXT,
    rssi INTEGER,
    freq_mhz INTEGER,
    channel INTEGER,
    vendor TEXT,
    category TEXT,
    association TEXT,
    first_seen TEXT,
    last_seen TEXT,
    ble_name TEXT,
    extra_json TEXT,
    FOREIGN KEY (sighting_id) REFERENCES sightings(id)
);

CREATE TABLE IF NOT EXISTS watchlist (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    value TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'Priority',
    note TEXT,
    created_at TEXT NOT NULL,
    UNIQUE(kind, value)
);

CREATE TABLE IF NOT EXISTS ignore_list (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    value TEXT NOT NULL,
    note TEXT,
    created_at TEXT NOT NULL,
    UNIQUE(kind, value)
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


class Store:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.executescript(SCHEMA)
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def save_sighting(
        self,
        devices: list[dict[str, Any]],
        *,
        lat: float | None = None,
        lon: float | None = None,
        note: str | None = None,
    ) -> dict[str, Any]:
        created = isoformat()
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO sightings (created_at, lat, lon, note, device_count) VALUES (?, ?, ?, ?, ?)",
                (created, lat, lon, note, len(devices)),
            )
            sighting_id = int(cur.lastrowid)
            for device in devices:
                self._conn.execute(
                    """
                    INSERT INTO sighting_devices (
                        sighting_id, radio, mac, ssid, rssi, freq_mhz, channel,
                        vendor, category, association, first_seen, last_seen, ble_name, extra_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        sighting_id,
                        device.get("radio"),
                        device.get("mac"),
                        device.get("ssid"),
                        device.get("rssi"),
                        device.get("freq_mhz"),
                        device.get("channel"),
                        device.get("vendor"),
                        device.get("category"),
                        device.get("association"),
                        device.get("first_seen"),
                        device.get("last_seen"),
                        device.get("ble_name"),
                        json.dumps(device.get("extra") or {}),
                    ),
                )
            self._conn.commit()
        return self.get_sighting(sighting_id)

    def get_sighting(self, sighting_id: int) -> dict[str, Any]:
        with self._lock:
            row = self._conn.execute("SELECT * FROM sightings WHERE id = ?", (sighting_id,)).fetchone()
            devices = self._conn.execute(
                "SELECT * FROM sighting_devices WHERE sighting_id = ? ORDER BY rssi DESC",
                (sighting_id,),
            ).fetchall()
        if row is None:
            raise KeyError(sighting_id)
        return self._sighting_dict(row, devices)

    def list_sightings(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM sightings ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            result = []
            for row in rows:
                devices = self._conn.execute(
                    "SELECT * FROM sighting_devices WHERE sighting_id = ? ORDER BY rssi DESC",
                    (row["id"],),
                ).fetchall()
                result.append(self._sighting_dict(row, devices))
        return result

    def all_sighting_devices(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT sd.*, s.created_at AS sighting_at, s.lat, s.lon
                FROM sighting_devices sd
                JOIN sightings s ON s.id = sd.sighting_id
                ORDER BY sd.sighting_id ASC
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def add_watchlist(self, kind: str, value: str, note: str | None = None, category: str = "Priority") -> dict[str, Any]:
        created = isoformat()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO watchlist (kind, value, category, note, created_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(kind, value) DO UPDATE SET note = excluded.note, category = excluded.category
                """,
                (kind, value, category, note, created),
            )
            self._conn.commit()
            row = self._conn.execute(
                "SELECT * FROM watchlist WHERE kind = ? AND value = ?",
                (kind, value),
            ).fetchone()
        return dict(row)

    def remove_watchlist(self, kind: str, value: str) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM watchlist WHERE kind = ? AND value = ?", (kind, value))
            self._conn.commit()

    def list_watchlist(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM watchlist ORDER BY id DESC").fetchall()
        return [dict(row) for row in rows]

    def add_ignore(self, kind: str, value: str, note: str | None = None) -> dict[str, Any]:
        created = isoformat()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO ignore_list (kind, value, note, created_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(kind, value) DO UPDATE SET note = excluded.note
                """,
                (kind, value, note, created),
            )
            self._conn.commit()
            row = self._conn.execute(
                "SELECT * FROM ignore_list WHERE kind = ? AND value = ?",
                (kind, value),
            ).fetchone()
        return dict(row)

    def remove_ignore(self, kind: str, value: str) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM ignore_list WHERE kind = ? AND value = ?", (kind, value))
            self._conn.commit()

    def list_ignore(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM ignore_list ORDER BY id DESC").fetchall()
        return [dict(row) for row in rows]

    def set_setting(self, key: str, value: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )
            self._conn.commit()

    def get_setting(self, key: str, default: str | None = None) -> str | None:
        with self._lock:
            row = self._conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        if row is None:
            return default
        return str(row["value"])

    @staticmethod
    def _sighting_dict(row: sqlite3.Row, devices: list[sqlite3.Row]) -> dict[str, Any]:
        payload = dict(row)
        payload["devices"] = [dict(device) for device in devices]
        return payload
