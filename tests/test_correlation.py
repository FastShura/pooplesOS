from pooplesos.ble import BleObservation
from pooplesos.wifi import WifiObservation


def _wifi(mac: str, ssid: str, rssi: int = -60, freq: int = 5180) -> WifiObservation:
    return WifiObservation(
        mac=mac,
        ssid=ssid,
        rssi=rssi,
        freq_mhz=freq,
        channel=36,
        frame_type="beacon",
        hidden=ssid in {"", "<hidden>"},
    )


def test_mark_snapshots_active_devices(engine):
    engine.observe_wifi(_wifi("00:1D:96:4A:11:20", "<hidden>", rssi=-58))
    engine.observe_wifi(_wifi("00:30:44:AA:10:01", "CP-FLEET-12", rssi=-64, freq=2462))
    sighting = engine.mark_patrol()
    assert sighting["device_count"] == 2
    macs = {item["mac"] for item in sighting["devices"]}
    assert "00:1D:96:4A:11:20" in macs
    stored = engine.store.list_sightings()
    assert stored[0]["id"] == sighting["id"]
    hidden = next(item for item in stored[0]["devices"] if item["mac"] == "00:1D:96:4A:11:20")
    assert hidden["ssid"] == "<hidden>"
    assert hidden["freq_mhz"] == 5180
    assert hidden["rssi"] == -58


def test_correlation_finds_repeated_mac_oui_and_ssid(engine):
    unknown_mac = "AC:DE:48:00:11:22"
    for rssi in (-70, -62):
        engine.observe_wifi(_wifi(unknown_mac, "UNIT-REPEATER", rssi=rssi))
        engine.observe_wifi(_wifi("00:14:6C:55:01:99", "NETGEAR-HOME", rssi=-55, freq=2412))
        engine.mark_patrol()

    correlations = engine.correlations()
    kinds = {(item["kind"], item["value"]) for item in correlations}
    assert ("mac", unknown_mac) in kinds
    assert ("oui", "AC:DE:48") in kinds
    assert ("ssid", "UNIT-REPEATER") in kinds
    mac_hit = next(item for item in correlations if item["kind"] == "mac" and item["value"] == unknown_mac)
    assert mac_hit["sighting_count"] >= 2


def test_single_mark_does_not_correlate(engine):
    engine.observe_wifi(_wifi("AC:DE:48:00:11:22", "UNIT-REPEATER"))
    engine.mark_patrol()
    correlations = engine.correlations()
    assert correlations == []


def test_ble_devices_are_included_in_mark(engine):
    engine.set_ble(True)
    engine.observe_ble(
        BleObservation(
            mac="00:25:DF:90:01:02",
            name="BWCDEVICE",
            rssi=-67,
            company_id=0x034D,
            service_uuids=["fe6b"],
            service_data="BWCDEVICE",
        )
    )
    sighting = engine.mark_patrol()
    radios = {item["radio"] for item in sighting["devices"]}
    assert "ble" in radios
