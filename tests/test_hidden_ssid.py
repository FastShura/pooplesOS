from pooplesos.models import HIDDEN_SSID, normalize_ssid
from pooplesos.wifi import craft_beacon_packet, parse_packet


def test_none_ssid_is_hidden():
    assert normalize_ssid(None) == HIDDEN_SSID


def test_empty_bytes_are_hidden():
    assert normalize_ssid(b"") == HIDDEN_SSID
    assert normalize_ssid(b"\x00\x00\x00") == HIDDEN_SSID


def test_whitespace_and_empty_string_are_hidden():
    assert normalize_ssid("") == HIDDEN_SSID
    assert normalize_ssid("   ") == HIDDEN_SSID
    assert normalize_ssid("\x00") == HIDDEN_SSID


def test_explicit_ssid_is_preserved():
    assert normalize_ssid("NETGEAR-HOME") == "NETGEAR-HOME"
    assert normalize_ssid(b"CP-FLEET-12") == "CP-FLEET-12"


def test_parser_flags_null_ssid_beacon_as_hidden():
    packet = craft_beacon_packet(bssid="00:1D:96:4A:11:20", ssid=None, rssi=-55, freq_mhz=5180)
    observation = parse_packet(packet)
    assert observation is not None
    assert observation.ssid == HIDDEN_SSID
    assert observation.hidden is True
    assert observation.mac == "00:1D:96:4A:11:20"
    assert observation.rssi == -55
    assert observation.freq_mhz == 5180
    assert observation.channel == 36


def test_parser_reads_explicit_ssid():
    packet = craft_beacon_packet(bssid="00:30:44:AA:10:01", ssid=b"CP-FLEET-12", rssi=-61, freq_mhz=2462)
    observation = parse_packet(packet)
    assert observation is not None
    assert observation.ssid == "CP-FLEET-12"
    assert observation.hidden is False
    assert observation.channel == 11
