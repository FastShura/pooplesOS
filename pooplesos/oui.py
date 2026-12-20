"""IEEE OUI vendor lookup with a bundled fallback table."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from pooplesos.models import is_locally_administered, normalize_mac, oui_prefix


IEEE_CANDIDATES = (
    Path("/usr/share/ieee-data/oui.txt"),
    Path("/usr/share/ieee-data/oui.csv"),
    Path("/usr/share/nmap/nmap-mac-prefixes"),
)


class OuiLookup:
    def __init__(self, fallback_path: Path | None = None) -> None:
        self._table: dict[str, str] = {}
        if fallback_path and fallback_path.exists():
            self._load_fallback(fallback_path)
        self._load_system_ieee()

    def _load_fallback(self, path: Path) -> None:
        data = json.loads(path.read_text(encoding="utf-8"))
        for prefix, vendor in data.items():
            self._table[self._key(prefix)] = vendor

    def _load_system_ieee(self) -> None:
        for candidate in IEEE_CANDIDATES:
            if not candidate.exists():
                continue
            try:
                if candidate.suffix == ".csv":
                    self._load_ieee_csv(candidate)
                elif candidate.name == "nmap-mac-prefixes":
                    self._load_nmap(candidate)
                else:
                    self._load_ieee_txt(candidate)
                return
            except OSError:
                continue

    def _load_ieee_txt(self, path: Path) -> None:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if "(hex)" not in line:
                continue
            prefix, _, vendor = line.partition("(hex)")
            vendor = vendor.strip()
            if vendor:
                self._table[self._key(prefix)] = vendor

    def _load_ieee_csv(self, path: Path) -> None:
        with path.open(encoding="utf-8", errors="replace", newline="") as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                assignment = (row.get("Assignment") or "").strip()
                vendor = (row.get("Organization Name") or "").strip()
                if assignment and vendor:
                    self._table[self._key(assignment)] = vendor

    def _load_nmap(self, path: Path) -> None:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line or line.startswith("#"):
                continue
            parts = line.split(None, 1)
            if len(parts) == 2:
                self._table[self._key(parts[0])] = parts[1].strip()

    @staticmethod
    def _key(prefix: str) -> str:
        hex_only = "".join(ch for ch in prefix.upper() if ch in "0123456789ABCDEF")
        return hex_only[:6]

    def lookup(self, mac: str | None) -> str:
        normalized = normalize_mac(mac)
        if not normalized:
            return "Unknown"
        if is_locally_administered(normalized):
            known = self._table.get(self._key(oui_prefix(normalized)))
            if known:
                return f"{known} (locally administered)"
            return "Randomized / locally administered"
        return self._table.get(self._key(oui_prefix(normalized)), "Unknown")
