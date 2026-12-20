from pooplesos.models import HIDDEN_SSID
from pooplesos.signatures import classify_observation


def test_axon_oui_is_priority(signatures, oui):
    result = classify_observation(
        signatures, oui, radio="ble", mac="00:25:DF:90:01:02", ble_name="BWCDEVICE"
    )
    assert result.category == "Priority"
    assert "Axon" in result.vendor or "Taser" in result.vendor or result.matched in {"oui", "company_id", "name", "service_data"}


def test_watchguard_video_oui_is_priority(signatures, oui):
    result = classify_observation(
        signatures, oui, radio="wifi", mac="00:1D:96:4A:11:20", ssid=HIDDEN_SSID
    )
    assert result.category == "Priority"
    assert "WatchGuard Video" in result.vendor


def test_watchguard_firewall_is_not_priority(signatures, oui):
    result = classify_observation(
        signatures, oui, radio="wifi", mac="00:90:7F:11:22:33", ssid="office-fw"
    )
    assert result.category != "Priority"


def test_cradlepoint_is_fleet(signatures, oui):
    result = classify_observation(
        signatures, oui, radio="wifi", mac="00:30:44:AA:10:01", ssid="random-name"
    )
    assert result.category == "Fleet"


def test_sierra_wireless_is_fleet(signatures, oui):
    result = classify_observation(
        signatures, oui, radio="wifi", mac="00:A0:D5:77:21:90", ssid="AIRLINK-RV"
    )
    assert result.category == "Fleet"


def test_ssid_pattern_getac_is_priority(signatures, oui):
    result = classify_observation(
        signatures, oui, radio="wifi", mac="A4:C3:F0:12:34:56", ssid="GETAC-MDT"
    )
    assert result.category == "Priority"


def test_residential_ssid(signatures, oui):
    result = classify_observation(
        signatures, oui, radio="wifi", mac="00:14:6C:55:01:99", ssid="NETGEAR-HOME"
    )
    assert result.category == "Residential"


def test_commercial_ssid(signatures, oui):
    result = classify_observation(
        signatures, oui, radio="wifi", mac="00:18:0A:10:20:30", ssid="Starbucks WiFi"
    )
    assert result.category == "Commercial"


def test_unknown_wifi_is_wifi_only(signatures, oui):
    result = classify_observation(
        signatures, oui, radio="wifi", mac="02:11:22:33:44:55", ssid="mystery-ap"
    )
    assert result.category == "Wi-Fi only"


def test_hidden_unknown_wifi_notes_hidden(signatures, oui):
    result = classify_observation(
        signatures, oui, radio="wifi", mac="02:11:22:33:44:66", ssid=""
    )
    assert result.category == "Wi-Fi only"
    assert "Hidden" in result.association


def test_axon_company_id_without_known_mac(signatures, oui):
    result = classify_observation(
        signatures,
        oui,
        radio="ble",
        mac="5A:11:22:33:44:55",
        ble_name="unknown",
        company_id=0x034D,
    )
    assert result.category == "Priority"


def test_bwcdevice_service_data(signatures, oui):
    result = classify_observation(
        signatures,
        oui,
        radio="ble",
        mac="5A:11:22:33:44:66",
        service_data="xxBWCDEVICEyy",
    )
    assert result.category == "Priority"


def test_oui_lookup_known_vendor(oui):
    vendor = oui.lookup("00:30:44:AA:10:01")
    assert "CradlePoint" in vendor or "Cradlepoint" in vendor
