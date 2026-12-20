from pooplesos.wifi import WifiObservation


def _obs(mac: str, ssid: str) -> WifiObservation:
    return WifiObservation(
        mac=mac,
        ssid=ssid,
        rssi=-60,
        freq_mhz=2412,
        channel=1,
        frame_type="beacon",
        hidden=False,
    )


def test_promote_mac_becomes_priority(engine):
    engine.observe_wifi(_obs("AC:DE:48:00:11:22", "UNIT-REPEATER"))
    live = engine.live_devices()
    assert live[0]["category"] != "Priority"
    engine.promote("mac", "AC:DE:48:00:11:22", note="seen on patrol marks")
    updated = engine.live_devices()
    assert updated[0]["category"] == "Priority"
    assert updated[0]["promoted"] is True
    watch = engine.store.list_watchlist()
    assert watch[0]["value"] == "AC:DE:48:00:11:22"


def test_promote_oui_and_ssid(engine):
    engine.promote("oui", "AC:DE:48")
    engine.promote("ssid", "UNIT-REPEATER")
    engine.observe_wifi(_obs("AC:DE:48:00:11:99", "OTHER"))
    engine.observe_wifi(_obs("02:00:00:00:00:01", "UNIT-REPEATER"))
    cats = {item["mac"]: item["category"] for item in engine.live_devices()}
    assert cats["AC:DE:48:00:11:99"] == "Priority"
    assert cats["02:00:00:00:00:01"] == "Priority"


def test_ignore_hides_device_from_live_radar(engine):
    engine.observe_wifi(_obs("00:14:6C:55:01:99", "NETGEAR-HOME"))
    assert len(engine.live_devices()) == 1
    engine.ignore("mac", "00:14:6C:55:01:99", note="home router")
    assert engine.live_devices() == []
    ignored = engine.live_devices(include_ignored=True)
    assert ignored[0]["ignored"] is True


def test_ignore_oui_filters_fleet_false_positive(engine):
    engine.observe_wifi(_obs("00:30:44:AA:10:01", "CP-FLEET-12"))
    assert engine.live_devices()[0]["category"] == "Fleet"
    engine.ignore("oui", "00:30:44", note="known commercial fleet")
    assert engine.live_devices() == []


def test_ignore_overrides_prior_promotion(engine):
    engine.promote("mac", "00:14:6C:55:01:99")
    engine.ignore("mac", "00:14:6C:55:01:99")
    watch_values = {item["value"] for item in engine.store.list_watchlist()}
    ignore_values = {item["value"] for item in engine.store.list_ignore()}
    assert "00:14:6C:55:01:99" not in watch_values
    assert "00:14:6C:55:01:99" in ignore_values


def test_ignored_correlation_is_suppressed(engine):
    mac = "AC:DE:48:00:11:22"
    for _ in range(2):
        engine.observe_wifi(_obs(mac, "UNIT-REPEATER"))
        engine.mark_patrol()
    assert any(item["value"] == mac for item in engine.correlations())
    engine.ignore("mac", mac)
    assert all(item["value"] != mac for item in engine.correlations())
