from pooplesos.config import Settings, default_demo_mode


def test_demo_mode_env_forces_demo(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "1")
    monkeypatch.delenv("LIVE_MODE", raising=False)
    assert default_demo_mode() is True
    assert Settings.from_env().demo_mode is True


def test_live_mode_disables_auto_demo(monkeypatch):
    monkeypatch.delenv("DEMO_MODE", raising=False)
    monkeypatch.setenv("LIVE_MODE", "1")
    assert default_demo_mode() is False


def test_port_falls_back_to_PORT(monkeypatch):
    monkeypatch.delenv("POOPLES_PORT", raising=False)
    monkeypatch.setenv("PORT", "9090")
    assert Settings.from_env().port == 9090
