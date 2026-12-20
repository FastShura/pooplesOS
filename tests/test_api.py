import time


def test_health_and_index(client):
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["ok"] is True
    assert health.json()["mode"] == "demo"
    index = client.get("/")
    assert index.status_code == 200
    assert "MARK PATROL CAR" in index.text
    assert "RADAR" in index.text


def test_demo_devices_appear(client):
    deadline = time.time() + 4
    devices = []
    while time.time() < deadline:
        devices = client.get("/api/devices").json()["devices"]
        if devices:
            break
        time.sleep(0.2)
    assert devices, "demo mode should stream simulated devices"
    ssids = {item["ssid"] for item in devices}
    assert "<hidden>" in ssids
    categories = {item["category"] for item in devices}
    assert "Priority" in categories or "Fleet" in categories


def test_ble_toggle_and_mark_workflow(client):
    client.post("/api/ble/start")
    deadline = time.time() + 4
    ble = []
    while time.time() < deadline:
        devices = client.get("/api/devices").json()["devices"]
        ble = [item for item in devices if item["radio"] == "ble"]
        if ble:
            break
        time.sleep(0.2)
    assert ble, "START BLE should surface simulated BLE devices"
    assert any(item["category"] == "Priority" for item in ble)

    mark = client.post("/api/mark", json={"note": "test mark"})
    assert mark.status_code == 200
    sighting = mark.json()["sighting"]
    assert sighting["device_count"] >= 1

    client.post("/api/ble/stop")
    status = client.get("/api/status").json()
    assert status["ble_enabled"] is False


def test_promote_ignore_and_mute_endpoints(client):
    deadline = time.time() + 4
    devices = []
    while time.time() < deadline:
        devices = client.get("/api/devices").json()["devices"]
        if devices:
            break
        time.sleep(0.2)
    target = devices[0]
    promote = client.post("/api/promote", json={"kind": "mac", "value": target["mac"]})
    assert promote.status_code == 200
    watch = client.get("/api/watchlist").json()["watchlist"]
    assert any(item["value"] == target["mac"] for item in watch)

    other = next(item for item in devices if item["mac"] != target["mac"])
    ignore = client.post("/api/ignore", json={"kind": "mac", "value": other["mac"]})
    assert ignore.status_code == 200
    live = client.get("/api/devices").json()["devices"]
    assert all(item["mac"] != other["mac"] for item in live)

    mute = client.post("/api/audio/mute", json={"muted": True})
    assert mute.json()["audio_muted"] is True


def test_websocket_streams_state(client):
    with client.websocket_connect("/ws") as ws:
        message = ws.receive_json()
        assert message["type"] == "state"
        payload = message["payload"]
        assert "devices" in payload
        assert "counts" in payload
        ws.send_text("ping")
        saw_pong = False
        for _ in range(8):
            reply = ws.receive_json()
            if reply.get("type") == "pong":
                saw_pong = True
                break
        assert saw_pong


def test_correlations_endpoint_after_two_marks(client):
    deadline = time.time() + 4
    while time.time() < deadline:
        if client.get("/api/devices").json()["devices"]:
            break
        time.sleep(0.2)
    client.post("/api/mark", json={})
    time.sleep(0.3)
    client.post("/api/mark", json={})
    correlations = client.get("/api/correlations").json()["correlations"]
    assert isinstance(correlations, list)
    assert correlations, "repeated demo devices should correlate across two marks"
