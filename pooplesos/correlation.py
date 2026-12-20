"""Cross-sighting correlation for repeated patrol-car marks."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Iterable

from pooplesos.models import HIDDEN_SSID, is_locally_administered, normalize_mac, oui_prefix


def correlate_sightings(
    devices: list[dict[str, Any]],
    *,
    min_sightings: int = 2,
    watchlist: Iterable[dict[str, Any]] | None = None,
    ignore_list: Iterable[dict[str, Any]] | None = None,
    known_priority_ouis: Iterable[str] | None = None,
) -> list[dict[str, Any]]:
    """Surface MACs, OUI prefixes, and SSIDs that repeat across patrol marks."""
    watch_keys = {_entry_key(item) for item in (watchlist or [])}
    ignore_keys = {_entry_key(item) for item in (ignore_list or [])}
    known_ouis = {item.upper() for item in (known_priority_ouis or [])}

    mac_sightings: dict[str, set[int]] = defaultdict(set)
    oui_sightings: dict[str, set[int]] = defaultdict(set)
    ssid_sightings: dict[str, set[int]] = defaultdict(set)
    mac_meta: dict[str, dict[str, Any]] = {}
    oui_meta: dict[str, dict[str, Any]] = {}
    ssid_meta: dict[str, dict[str, Any]] = {}

    for row in devices:
        sighting_id = int(row["sighting_id"])
        mac = normalize_mac(row.get("mac"))
        ssid = row.get("ssid") or HIDDEN_SSID
        prefix = oui_prefix(mac)
        vendor = row.get("vendor") or "Unknown"
        category = row.get("category") or "Wi-Fi only"

        if mac:
            mac_sightings[mac].add(sighting_id)
            mac_meta[mac] = {
                "mac": mac,
                "ssid": ssid,
                "vendor": vendor,
                "category": category,
                "radio": row.get("radio"),
                "oui": prefix,
            }
        if prefix and not is_locally_administered(mac):
            oui_sightings[prefix].add(sighting_id)
            oui_meta[prefix] = {"oui": prefix, "vendor": vendor, "category": category}
        if ssid and ssid != HIDDEN_SSID:
            key = ssid.strip()
            ssid_sightings[key].add(sighting_id)
            ssid_meta[key] = {"ssid": key, "vendor": vendor, "category": category}

    results: list[dict[str, Any]] = []

    for mac, sightings in mac_sightings.items():
        if len(sightings) < min_sightings:
            continue
        if ("mac", mac) in watch_keys or ("mac", mac) in ignore_keys:
            continue
        meta = mac_meta[mac]
        if ("oui", meta["oui"]) in ignore_keys or ("ssid", meta["ssid"]) in ignore_keys:
            continue
        results.append(
            {
                "kind": "mac",
                "value": mac,
                "sighting_count": len(sightings),
                "sighting_ids": sorted(sightings),
                "vendor": meta["vendor"],
                "ssid": meta["ssid"],
                "category": meta["category"],
                "radio": meta["radio"],
                "oui": meta["oui"],
                "reason": f"MAC seen in {len(sightings)} patrol marks",
            }
        )

    for prefix, sightings in oui_sightings.items():
        if len(sightings) < min_sightings:
            continue
        if ("oui", prefix) in watch_keys or ("oui", prefix) in ignore_keys:
            continue
        if prefix in known_ouis:
            continue
        meta = oui_meta[prefix]
        results.append(
            {
                "kind": "oui",
                "value": prefix,
                "sighting_count": len(sightings),
                "sighting_ids": sorted(sightings),
                "vendor": meta["vendor"],
                "category": meta["category"],
                "reason": f"OUI {prefix} repeated across {len(sightings)} patrol marks",
            }
        )

    for ssid, sightings in ssid_sightings.items():
        if len(sightings) < min_sightings:
            continue
        if ("ssid", ssid) in watch_keys or ("ssid", ssid) in ignore_keys:
            continue
        meta = ssid_meta[ssid]
        results.append(
            {
                "kind": "ssid",
                "value": ssid,
                "sighting_count": len(sightings),
                "sighting_ids": sorted(sightings),
                "vendor": meta["vendor"],
                "category": meta["category"],
                "reason": f"SSID '{ssid}' repeated across {len(sightings)} patrol marks",
            }
        )

    results.sort(key=lambda item: (-item["sighting_count"], item["kind"], item["value"]))
    return results


def _entry_key(item: dict[str, Any]) -> tuple[str, str]:
    kind = str(item.get("kind") or "").lower()
    value = str(item.get("value") or "")
    if kind == "mac":
        value = normalize_mac(value)
    elif kind == "oui":
        value = value.upper()
    return kind, value
