from pooplesos.rssi import RssiTracker, compute_trend


def test_short_history_is_pacing():
    assert compute_trend([-80, -79, -78]) == "pacing"


def test_rising_rssi_is_approaching():
    samples = [-88, -86, -84, -80, -70, -62, -55, -50]
    assert compute_trend(samples) == "approaching"


def test_falling_rssi_is_receding():
    samples = [-50, -54, -58, -62, -70, -78, -84, -88]
    assert compute_trend(samples) == "receding"


def test_stable_rssi_is_pacing():
    samples = [-66, -65, -66, -67, -66, -65, -66, -66]
    assert compute_trend(samples) == "pacing"


def test_tracker_records_history_and_trend():
    tracker = RssiTracker()
    for value in [-90, -86, -80, -72, -64, -58]:
        tracker.add(value)
    assert tracker.history()[-1] == -58
    assert tracker.trend() == "approaching"
