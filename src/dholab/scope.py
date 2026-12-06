"""Rigol DHO800/900 SCPI over USBTMC. All access belongs to one worker."""

import math
import re
import struct
from contextlib import ExitStack
from time import monotonic

import libusb_package
import pyvisa
import usb.util

from .model import Frame, Settings, Trace

MODELS = {
    "DHO802": 2,
    "DHO812": 2,
    "DHO804": 4,
    "DHO814": 4,
    "DHO914": 4,
    "DHO914S": 4,
    "DHO924": 4,
    "DHO924S": 4,
}
RIGOL = 0x1AB1
UNITS = {"VOLT": "V", "AMP": "A", "WATT": "W", "UNKN": ""}


def discover() -> list[str]:
    # ResourceManager.list_resources also probes TCP/IP in PyVISA-py.
    names = []
    for device in libusb_package.find(find_all=True, idVendor=RIGOL):
        try:
            interface = next(
                (
                    i
                    for cfg in device
                    for i in cfg
                    if i.bInterfaceClass == 254 and i.bInterfaceSubClass == 3
                ),
                None,
            )
            if interface is not None and device.serial_number:
                names.append(
                    f"USB0::{RIGOL}::{device.idProduct}::{device.serial_number}::{interface.bInterfaceNumber}::INSTR"
                )
        finally:
            usb.util.dispose_resources(device)
    return sorted(names)


def block(raw: bytes) -> bytes:
    if len(raw) < 3 or raw[:1] != b"#" or not 49 <= raw[1] <= 57:
        raise ValueError("Invalid USB binary header.")
    pos = 2 + raw[1] - 48
    if len(raw) < pos or not raw[2:pos].isdigit():
        raise ValueError("Invalid USB block length.")
    end = pos + int(raw[2:pos])
    if end > len(raw) or raw[end:] not in (b"", b"\n", b"\r\n"):
        raise ValueError("Incomplete USB block or unexpected trailing data.")
    return raw[pos:end]


def decode(preamble: str, raw: bytes) -> Trace:
    # Programming Guide §3.28. WORD is unsigned little-endian on the DHO802.
    form, mode, points, _, dt, x0, xref, dy, y0, yref = map(float, preamble.split(","))
    data = block(raw)
    if (
        form != 1
        or mode != 0
        or not 1 <= points <= 1000
        or len(data) != points * 2
        or dt <= 0
        or dy <= 0
        or not all(map(math.isfinite, (dt, x0, xref, dy, y0, yref)))
    ):
        raise ValueError("The waveform does not match the WORD/NORM preamble.")
    return Trace(
        x0 - xref * dt,
        dt,
        tuple((v - y0 - yref) * dy for (v,) in struct.iter_unpack("<H", data)),
    )


FIELDS = {
    "time": "TIM:MAIN:SCAL",
    "delay": "TIM:MAIN:OFFS",
    "sweep": "TRIG:SWE",
    "source": "TRIG:EDGE:SOUR",
    "slope": "TRIG:EDGE:SLOP",
    "level": "TRIG:EDGE:LEV",
}
CHANNEL = {"enabled": "DISP", "scale": "SCAL", "offset": "OFFS", "coupling": "COUP"}
ACTIONS = {"run": "RUN", "stop": "STOP", "single": "SING", "auto": "AUT"}
TRANSFER = ("SOUR", "MODE", "FORM", "STAR", "STOP")


def command(key: str) -> str:
    if key in FIELDS:
        return ":" + FIELDS[key]
    ch, field = key.split(".")
    if not re.fullmatch("CH[1-4]", ch):
        raise ValueError(key)
    return f":CHAN{ch[-1]}:{CHANNEL[field]}"


class Scope:
    def __init__(self, address: str):
        if not re.fullmatch(r"USB0::6833::\d+::[^:]+::\d+::INSTR", address):
            raise ValueError("Select a Rigol USB instrument.")
        self.resources = ExitStack()
        self.changed = False
        self.refresh_at = 0.0
        self.source = None
        self.settings: Settings = {}
        try:
            libusb_package.get_libusb1_backend()
            manager = pyvisa.ResourceManager("@py")
            self.resources.callback(manager.close)
            self.io = manager.open_resource(
                address, timeout=2500, write_termination="\n"
            )
            self.resources.callback(self.io.close)
            vendor, model, serial, firmware = self.ask("*IDN?").split(",", 3)
            if "RIGOL" not in vendor.upper() or model not in MODELS:
                raise ValueError(f"Unsupported model: {vendor} {model}")
            self.name = f"Rigol {model}   ·   {serial}   ·   FW {firmware}"
            self.count = MODELS[model]
            self.saved = {k: self.ask(f":WAV:{k}?") for k in TRANSFER}
        except Exception:
            self.resources.close()
            raise

    def ask(self, q: str) -> str:
        return self.io.query(q).strip()

    def close(self):
        try:
            if self.changed:
                self.io.write(":WAV:STAR 1")
                for k in ("SOUR", "MODE", "FORM", "STOP", "STAR"):
                    # Freshly booted firmware may report STOP=0, outside the writable range.
                    if k in ("STAR", "STOP") and int(self.saved[k]) < 1:
                        continue
                    self.io.write(f":WAV:{k} {self.saved[k]}")
        finally:
            self.resources.close()

    def apply(self, key, value):
        self.refresh_at = 0.0
        if key in ACTIONS:
            self.io.write(":" + ACTIONS[key])
        else:
            if isinstance(value, bool):
                value = int(value)
            self.io.write(f"{command(key)} {value}")

    def read_settings(self, enabled: Settings) -> Settings:
        def get(key):
            return self.ask(command(key) + "?")

        s: Settings = {
            "rate": float(self.ask(":ACQ:SRAT?")),
            "time": float(get("time")),
            "delay": float(get("delay")),
            "trigger": self.ask(":TRIG:MODE?"),
            "sweep": get("sweep"),
        }
        if s["trigger"] == "EDGE":
            s.update(
                source=get("source"), slope=get("slope"), level=float(get("level"))
            )
        for n in range(1, self.count + 1):
            p = f"CH{n}."
            s[p + "enabled"] = enabled[p + "enabled"]
            s[p + "scale"] = float(get(p + "scale"))
            s[p + "offset"] = float(get(p + "offset"))
            s[p + "coupling"] = get(p + "coupling")
            s[p + "unit"] = UNITS[self.ask(f":CHAN{n}:UNIT?")]
            if float(s[p + "scale"]) <= 0:
                raise ValueError("Invalid vertical scale.")
        if float(s["time"]) <= 0:
            raise ValueError("Invalid timebase.")
        return s

    def read(self) -> Frame:
        # Refresh front-panel settings periodically and immediately after edits.
        # Always read the preamble alongside the samples for correct calibration.
        enabled = {
            f"CH{n}.enabled": self.ask(f":CHAN{n}:DISP?") in ("1", "ON")
            for n in range(1, self.count + 1)
        }
        if monotonic() >= self.refresh_at or any(
            self.settings.get(k) != v for k, v in enabled.items()
        ):
            self.settings = self.read_settings(enabled)
            self.refresh_at = monotonic() + 1.5
            self.source = None
        s = self.settings | {"status": self.ask(":TRIG:STAT?")}
        traces = {}
        for n in range(1, self.count + 1):
            if not s[f"CH{n}.enabled"]:
                continue
            if self.source != n:
                self.changed = True
                self.io.write(f":WAV:SOUR CHAN{n}")
                if self.source is None:
                    self.io.write(":WAV:MODE NORM")
                    self.io.write(":WAV:FORM WORD")
                    self.io.write(":WAV:STAR 1")
                    self.io.write(":WAV:STOP 1000")
                self.source = n
            pre = self.ask(":WAV:PRE?")
            self.io.write(":WAV:DATA?")
            traces[n] = decode(pre, self.io.read_raw())
        return Frame(self.name, self.count, s, traces)
