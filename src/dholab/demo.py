"""Offline signal source for exploring the interface."""

from math import sin, tau

from .model import Frame, Trace


class Demo:
    def __init__(self):
        self.phase = 0
        self.s = {
            "time": 0.0005,
            "delay": 0.0,
            "status": "RUN",
            "rate": 1e9,
            "trigger": "EDGE",
            "sweep": "AUTO",
            "source": "CHAN1",
            "slope": "POS",
            "level": 0.0,
        }
        for n, offset in [(1, 0.85), (2, -0.85)]:
            self.s.update(
                {
                    f"CH{n}.{k}": v
                    for k, v in {
                        "enabled": True,
                        "scale": 0.5,
                        "offset": offset,
                        "coupling": "DC",
                        "unit": "V",
                    }.items()
                }
            )

    def apply(self, key, value):
        if key == "auto":
            self.__init__()
        elif key in ("run", "stop", "single"):
            self.s["status"] = "RUN" if key == "run" else "STOP"
        else:
            self.s[key] = value

    def read(self):
        s = self.s
        if s["status"] == "RUN":
            self.phase += 0.015
        start = s["delay"] - 5 * s["time"]
        dt = s["time"] / 100
        traces = {}
        for n in (1, 2):
            if not s[f"CH{n}.enabled"]:
                continue

            def signal(t, n=n):
                if s[f"CH{n}.coupling"] == "GND":
                    return 0.0
                x = tau * 1000 * t
                return (
                    0.60 * sin(x)
                    if n == 1
                    else 0.45 * sin(x + 0.8 + 0.12 * sin(self.phase))
                    + 0.12 * sin(3 * x)
                )

            traces[n] = Trace(
                start, dt, tuple(signal(start + i * dt) for i in range(1000))
            )
        return Frame("Demo   ·   Simulated signals", 2, s.copy(), traces)

    def close(self):
        pass
