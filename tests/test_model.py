import csv
import math
import struct

import pytest

from dholab.model import Frame, Trace, fmt, parse, step
from dholab.scope import block, decode


@pytest.mark.parametrize(
    ("text", "unit", "expected"),
    [
        ("0,5 V", "V", 0.5),
        ("-125 mV", "V", -0.125),
        ("2 us", "s", 2e-6),
        ("3 μs", "s", 3e-6),
        ("1e-6", "s", 1e-6),
    ],
)
def test_units(text, unit, expected):
    assert parse(text, unit) == pytest.approx(expected)
    assert parse(fmt(expected, unit), unit) == pytest.approx(expected)


@pytest.mark.parametrize("text", ["nan", "1e999", "1 Hz", "", ":RUN", "2;*RST"])
def test_invalid_input(text):
    with pytest.raises(ValueError):
        parse(text, "V")


def test_steps():
    assert step(0.5, 1) == 1
    assert step(0.001, -1) == 0.0005
    assert step(0.003, 1) == 0.005


def test_word_and_origins():
    data = struct.pack("<3H", 0, 32768, 65535)
    trace = decode("1,0,3,1,0.5,-1,2,0.25,-4,32768", b"#9000000006" + data + b"\n")
    assert trace == Trace(-2, 0.5, (-8191, 1, 8192.75))
    assert block(b"#12\n\r\r\n") == b"\n\r"


@pytest.mark.parametrize("raw", [b"", b"#0", b"#2a1x", b"#15ab", b"#11xy", b"abc"])
def test_incomplete_or_malformed_block(raw):
    with pytest.raises(ValueError):
        block(raw)


def test_mismatched_count():
    with pytest.raises(ValueError):
        decode("1,0,2,1,1,0,0,1,0,0", b"#12ab")


def test_metrics():
    signal = Trace(0, 0.00001, tuple(math.sin(math.tau * i / 100) for i in range(1000)))
    assert signal.metrics() == pytest.approx((2, 2**-0.5, 0, 1000))
    assert Trace(0, 1, (3, 3, 3)).metrics() == (0, 3, 3, None)
    assert Trace(0, 1, (-1, 1)).frequency() is None


def test_independent_csv_axes():
    f = Frame(
        "demo",
        2,
        {"CH1.unit": "V", "CH2.unit": "A"},
        {1: Trace(-1, 1, (1, 2)), 2: Trace(3, 0.1, (4,))},
    )
    assert list(csv.reader(f.csv().decode().splitlines())) == [
        ["CH1_time_s", "CH1_V", "CH2_time_s", "CH2_A"],
        ["-1", "1", "3.0", "4"],
        ["0", "2", "", ""],
    ]
