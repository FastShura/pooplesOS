"""Signature database loading and device classification."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from pooplesos.models import HIDDEN_SSID, normalize_mac, normalize_ssid, oui_prefix
from pooplesos.oui import OuiLookup


@dataclass
class Classification:
    category: str
    vendor: str
    association: str
    promoted: bool = False
    ignored: bool = False
    matched: str | None = None


@dataclass
class SignatureDB:
    raw: dict[str, Any]
    oui_rules: dict[str, dict[str, Any]] = field(default_factory=dict)
    ssid_rules: list[tuple[re.Pattern[str], dict[str, Any]]] = field(default_factory=list)
    ble_rules: list[dict[str, Any]] = field(default_factory=list)
    vendor_hints: list[tuple[re.Pattern[str], dict[str, Any]]] = field(default_factory=list)

    @classmethod
    def load(cls, path: Path) -> "SignatureDB":
        raw = json.loads(path.read_text(encoding="utf-8"))
        db = cls(raw=raw)
        for rule in raw.get("oui", []):
            db.oui_rules[normalize_mac(rule["prefix"] + ":00:00:00")[:8]] = rule
            db.oui_rules[rule["prefix"].upper()] = rule
        for rule in raw.get("ssid_patterns", []):
            db.ssid_rules.append((re.compile(rule["pattern"]), rule))
        for rule in raw.get("ble_patterns", []):
            compiled = dict(rule)
            if "pattern" in rule:
                compiled["_regex"] = re.compile(rule["pattern"])
            db.ble_rules.append(compiled)
        for rule in raw.get("vendor_hints", []):
            db.vendor_hints.append((re.compile(rule["pattern"]), rule))
        return db

    def classify(
        self,
        *,
        radio: str,
        mac: str,
        ssid: str | None,
        vendor: str,
        ble_name: str | None = None,
        company_id: int | None = None,
        service_uuids: Iterable[str] | None = None,
        service_data: str | bytes | None = None,
        watchlist: Iterable[dict[str, str]] | None = None,
        ignore_list: Iterable[dict[str, str]] | None = None,
    ) -> Classification:
        mac_n = normalize_mac(mac)
        prefix = oui_prefix(mac_n)
        display_ssid = normalize_ssid(ssid)
        hidden = display_ssid == HIDDEN_SSID

        if _list_hit(ignore_list, mac_n, prefix, display_ssid, ble_name):
            return Classification(
                category="Wi-Fi only" if radio == "wifi" else "Commercial",
                vendor=vendor,
                association="Ignored false positive",
                ignored=True,
                matched="ignore",
            )

        promoted = _list_hit(watchlist, mac_n, prefix, display_ssid, ble_name)
        if promoted:
            return Classification(
                category="Priority",
                vendor=vendor,
                association=f"User watchlist ({promoted})",
                promoted=True,
                matched="watchlist",
            )

        if radio == "ble":
            ble_hit = self._match_ble(mac_n, prefix, ble_name, company_id, service_uuids, service_data)
            if ble_hit:
                return Classification(
                    category=ble_hit["category"],
                    vendor=vendor if vendor != "Unknown" else ble_hit.get("note", vendor),
                    association=ble_hit.get("note", "BLE signature match"),
                    matched=ble_hit.get("type"),
                )

        oui_hit = self.oui_rules.get(prefix)
        if oui_hit:
            return Classification(
                category=oui_hit["category"],
                vendor=oui_hit.get("vendor") or vendor,
                association=oui_hit.get("note", "OUI signature match"),
                matched="oui",
            )

        if not hidden:
            for regex, rule in self.ssid_rules:
                if regex.search(display_ssid):
                    return Classification(
                        category=rule["category"],
                        vendor=vendor,
                        association=rule.get("note", "SSID signature match"),
                        matched="ssid",
                    )

        if ble_name:
            for regex, rule in self.ssid_rules:
                if regex.search(ble_name):
                    return Classification(
                        category=rule["category"],
                        vendor=vendor,
                        association=rule.get("note", "Name signature match"),
                        matched="name",
                    )

        for regex, rule in self.vendor_hints:
            if vendor and regex.search(vendor):
                return Classification(
                    category=rule["category"],
                    vendor=vendor,
                    association="Vendor hint",
                    matched="vendor",
                )

        if radio == "ble":
            return Classification(
                category="Commercial",
                vendor=vendor,
                association="Unclassified BLE advert",
                matched=None,
            )

        if hidden:
            return Classification(
                category="Wi-Fi only",
                vendor=vendor,
                association="Hidden SSID",
                matched=None,
            )

        return Classification(
            category="Wi-Fi only",
            vendor=vendor,
            association="Unclassified Wi-Fi",
            matched=None,
        )

    def _match_ble(
        self,
        mac: str,
        prefix: str,
        ble_name: str | None,
        company_id: int | None,
        service_uuids: Iterable[str] | None,
        service_data: str | bytes | None,
    ) -> dict[str, Any] | None:
        uuids = {_normalize_uuid(item) for item in (service_uuids or [])}
        payload = _service_data_text(service_data)
        for rule in self.ble_rules:
            kind = rule.get("type")
            if kind == "oui" and prefix == rule.get("value", "").upper():
                return rule
            if kind == "company_id" and company_id is not None:
                expected = int(str(rule.get("value")), 0)
                if company_id == expected:
                    return rule
            if kind == "service_uuid" and _normalize_uuid(rule.get("value", "")) in uuids:
                return rule
            if kind == "service_data" and payload and str(rule.get("value", "")).upper() in payload.upper():
                return rule
            if kind == "name" and ble_name and rule.get("_regex") and rule["_regex"].search(ble_name):
                return rule
        return None


def _normalize_uuid(value: str) -> str:
    text = value.lower().replace("-", "")
    if text.startswith("0000") and len(text) >= 8:
        return text[4:8]
    if len(text) >= 4:
        return text[-4:] if len(text) > 4 and text.startswith("0000") else text[:4] if len(text) == 4 else text
    return text


def _service_data_text(service_data: str | bytes | None) -> str:
    if service_data is None:
        return ""
    if isinstance(service_data, bytes):
        try:
            return service_data.decode("utf-8", errors="ignore") + service_data.hex()
        except Exception:
            return service_data.hex()
    return str(service_data)


def _list_hit(
    entries: Iterable[dict[str, str]] | None,
    mac: str,
    prefix: str,
    ssid: str,
    ble_name: str | None,
) -> str | None:
    if not entries:
        return None
    for entry in entries:
        kind = (entry.get("kind") or "").lower()
        value = (entry.get("value") or "").strip()
        if not value:
            continue
        if kind == "mac" and normalize_mac(value) == mac:
            return f"mac {mac}"
        if kind == "oui" and value.upper() == prefix:
            return f"oui {prefix}"
        if kind == "ssid" and ssid != HIDDEN_SSID and value.lower() == ssid.lower():
            return f"ssid {ssid}"
        if kind == "ble_name" and ble_name and value.lower() == ble_name.lower():
            return f"ble {ble_name}"
        if kind == "pattern":
            haystacks = [ssid, ble_name or "", mac, prefix]
            if any(value.lower() in (item or "").lower() for item in haystacks):
                return f"pattern {value}"
    return None


def classify_observation(
    db: SignatureDB,
    oui: OuiLookup,
    *,
    radio: str,
    mac: str,
    ssid: str | None = None,
    ble_name: str | None = None,
    company_id: int | None = None,
    service_uuids: Iterable[str] | None = None,
    service_data: str | bytes | None = None,
    watchlist: Iterable[dict[str, str]] | None = None,
    ignore_list: Iterable[dict[str, str]] | None = None,
) -> Classification:
    vendor = oui.lookup(mac)
    return db.classify(
        radio=radio,
        mac=mac,
        ssid=ssid,
        vendor=vendor,
        ble_name=ble_name,
        company_id=company_id,
        service_uuids=service_uuids,
        service_data=service_data,
        watchlist=watchlist,
        ignore_list=ignore_list,
    )
