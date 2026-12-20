"""Rolling RSSI history and proximity trend."""

from __future__ import annotations

from collections import deque


class RssiTracker:
    def __init__(self, maxlen: int = 16) -> None:
        self.samples: deque[int] = deque(maxlen=maxlen)

    def add(self, rssi: int) -> None:
        self.samples.append(int(rssi))

    def history(self) -> list[int]:
        return list(self.samples)

    def trend(self) -> str:
        return compute_trend(list(self.samples))


def compute_trend(samples: list[int], min_samples: int = 4, threshold_db: float = 3.0) -> str:
    """Classify proximity from RSSI history.

    Stronger signals are less negative, so a rising RSSI means the emitter is
    approaching. Needs at least ``min_samples`` observations.
    """
    if len(samples) < min_samples:
        return "pacing"
    midpoint = len(samples) // 2
    older = samples[:midpoint]
    newer = samples[midpoint:]
    if not older or not newer:
        return "pacing"
    delta = (sum(newer) / len(newer)) - (sum(older) / len(older))
    if delta >= threshold_db:
        return "approaching"
    if delta <= -threshold_db:
        return "receding"
    return "pacing"
