from pooplesos.demo import DemoFeed
from pooplesos.models import HIDDEN_SSID, normalize_ssid


def test_demo_feed_includes_hidden_5ghz_and_fleet():
    feed = DemoFeed()
    wifi = feed.wifi_observations()
    assert any(item.hidden or normalize_ssid(item.ssid) == HIDDEN_SSID for item in wifi)
    assert any(item.freq_mhz and item.freq_mhz >= 5000 for item in wifi)
    assert any(item.ssid == "CP-FLEET-12" for item in wifi)
    ble = feed.ble_observations()
    assert any(item.mac.startswith("00:25:DF") for item in ble)
    assert any(item.service_data == "BWCDEVICE" for item in ble)
