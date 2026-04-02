"""Weight smoothing: EMA, moving averages, and deltas."""

from __future__ import annotations

import math


def ema_smooth(weights: list[float | None], beta: float = 0.1) -> list[float | None]:
    """Exponential moving average with carry-forward on None values.

    First non-None value initialises the series. Leading Nones are
    preserved as None in the output. NaN/inf values are treated as None.
    """
    result: list[float | None] = []
    prev: float | None = None

    for w in weights:
        # Treat NaN/inf as missing data
        if w is not None and (math.isnan(w) or math.isinf(w)):
            w = None

        if prev is None:
            if w is None:
                result.append(None)
            else:
                prev = w
                result.append(prev)
        else:
            if w is None:
                result.append(prev)
            else:
                prev = beta * w + (1.0 - beta) * prev
                result.append(prev)

    return result


def moving_average(
    values: list[float | None], window: int
) -> list[float | None]:
    """Trailing moving average, None-aware.

    At each position, averages up to `window` preceding non-None values
    (including the current position). Returns None only when there are
    zero non-None values in the window.
    """
    result: list[float | None] = []
    for i in range(len(values)):
        start = max(0, i - window + 1)
        window_vals = [v for v in values[start : i + 1] if v is not None]
        if window_vals:
            result.append(sum(window_vals) / len(window_vals))
        else:
            result.append(None)
    return result


def compute_delta(smoothed: list[float]) -> list[float]:
    """Day-over-day differences; first element is 0.0."""
    if not smoothed:
        return []
    deltas = [0.0]
    for i in range(1, len(smoothed)):
        deltas.append(smoothed[i] - smoothed[i - 1])
    return deltas
