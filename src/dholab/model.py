"""Signal processing and display units, independent of Qt and USB."""

import csv
import io
import itertools
import math
import re
from dataclasses import dataclass
from statistics import fmean, median

PREFIX = dict(
    zip(("p", "n", "µ", "m", "", "k", "M", "G", "T"), range(-12, 13, 3), strict=True)
)
FACTORS = {p: 10.0**e for p, e in PREFIX.items()} | {"u": 1e-6, "K": 1e3}


def fmt(value: float | None, unit: str, digits=4) -> str:
    if value is None or not math.isfinite(value):
        return "—"
    if abs(value) < 1e-15:
        value = 0.0
    exponent = (
        max(-12, min(12, 3 * math.floor(math.log10(abs(value)) / 3))) if value else 0
    )
    prefix = next(p for p, e in PREFIX.items() if e == exponent)
    return f"{value / 10**exponent:.{digits}g} {prefix}{unit}".strip()


def parse(text: str, unit: str) -> float:
    raw = text.strip().replace(",", ".").replace("μ", "µ")
    if unit and raw.endswith(unit):
        raw = raw[: -len(unit)].strip()
    match = re.fullmatch(
        r"([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)\s*([pnµumkKMGT]?)", raw
    )
    if not match:
        raise ValueError(
            "Enter a number with an optional unit, such as 500 mV or 2 us."
        )
    value = float(match[1]) * FACTORS[match[2]]
    if not math.isfinite(value):
        raise ValueError("Value out of range.")
    return value


def step(value: float, direction: int) -> float:
    """Move to the next 1-2-5 division even from a fine scale."""
    base = 10 ** math.floor(math.log10(value))
    options = [base * n for n in (0.5, 1, 2, 5, 10, 20)]
    if direction > 0:
        return next(n for n in options if n > value * 1.000001)
    return next(n for n in reversed(options) if n < value * 0.999999)


@dataclass(frozen=True)
class Trace:
    start: float
    dt: float
    values: tuple[float, ...]

    def frequency(self) -> float | None:
        """Median period between rising midpoint crossings with hysteresis."""
        low, high = min(self.values), max(self.values)
        if high == low:
            return None
        mid = (low + high) / 2
        band = (high - low) * 0.1
        armed = False
        crossing = None
        edges = []
        for i, y in enumerate(self.values):
            if y <= mid - band:
                armed = True
                crossing = None
            elif armed:
                prev = self.values[i - 1]
                if prev < mid <= y:
                    crossing = i - 1 + (mid - prev) / (y - prev)
                if y >= mid + band and crossing is not None:
                    edges.append(crossing)
                    armed = False
        if len(edges) < 2:
            return None
        return 1 / (self.dt * median(b - a for a, b in itertools.pairwise(edges)))

    def metrics(self):
        y = self.values
        return (
            max(y) - min(y),
            math.sqrt(fmean(v * v for v in y)),
            fmean(y),
            self.frequency(),
        )


type Settings = dict[str, float | str | bool]


@dataclass(frozen=True)
class Frame:
    name: str
    count: int
    settings: Settings
    traces: dict[int, Trace]

    def csv(self) -> bytes:
        # Separate time columns preserve each channel's actual preamble.
        out = io.StringIO(newline="")
        writer = csv.writer(out)
        writer.writerow(
            [
                label
                for n in self.traces
                for label in (
                    f"CH{n}_time_s",
                    f"CH{n}_{self.settings[f'CH{n}.unit'] or 'value'}",
                )
            ]
        )
        for i in range(max(len(t.values) for t in self.traces.values())):
            writer.writerow(
                [
                    value
                    for t in self.traces.values()
                    for value in (
                        (t.start + i * t.dt, t.values[i])
                        if i < len(t.values)
                        else ("", "")
                    )
                ]
            )
        return out.getvalue().encode()
