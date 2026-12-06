import os
from unittest.mock import Mock

import pytest

from dholab import scope

ADDRESS = "USB0::6833::1101::TEST::0::INSTR"


@pytest.fixture
def visa(monkeypatch):
    manager = Mock()
    io = manager.open_resource.return_value
    replies = {
        "*IDN?": "RIGOL TECHNOLOGIES,DHO802,TEST,00.01.05",
        ":WAV:SOUR?": "CHAN2",
        ":WAV:MODE?": "NORM",
        ":WAV:FORM?": "BYTE",
        ":WAV:STAR?": "2",
        ":WAV:STOP?": "50",
        ":ACQ:SRAT?": "1e9",
        ":TIM:MAIN:SCAL?": "0.001",
        ":TIM:MAIN:OFFS?": "0",
        ":TRIG:MODE?": "EDGE",
        ":TRIG:STAT?": "STOP",
        ":TRIG:SWE?": "AUTO",
        ":TRIG:EDGE:SOUR?": "CHAN1",
        ":TRIG:EDGE:SLOP?": "POS",
        ":TRIG:EDGE:LEV?": "0",
        ":WAV:PRE?": "1,0,2,1,1e-5,-0.005,0,0.1,0,32768",
    }
    for n in (1, 2):
        replies.update(
            {
                f":CHAN{n}:{k}?": v
                for k, v in {
                    "DISP": str(2 - n),
                    "SCAL": "1",
                    "OFFS": "0",
                    "COUP": "DC",
                    "UNIT": "VOLT",
                }.items()
            }
        )
    io.query.side_effect = replies.__getitem__
    io.read_raw.return_value = b"#14\x00\x80\x0a\x80\n"
    monkeypatch.setattr(scope.pyvisa, "ResourceManager", lambda backend: manager)
    return manager, io, replies


def test_read_and_restore(visa):
    manager, io, replies = visa
    device = scope.Scope(ADDRESS)
    f = device.read()
    assert list(f.traces) == [1]
    assert f.traces[1].values == (0.0, 1.0)
    replies[":CHAN2:DISP?"] = "1"
    assert len(device.read().traces) == 2
    device.close()
    commands = [call.args[0] for call in io.write.call_args_list]
    assert all(c.startswith(":WAV:") for c in commands)
    assert commands[-6:] == [
        ":WAV:STAR 1",
        ":WAV:SOUR CHAN2",
        ":WAV:MODE NORM",
        ":WAV:FORM BYTE",
        ":WAV:STOP 50",
        ":WAV:STAR 2",
    ]
    io.close.assert_called_once()
    manager.close.assert_called_once()


def test_controls(visa):
    _, io, _ = visa
    device = scope.Scope(ADDRESS)
    for k, v in [
        ("run", None),
        ("stop", None),
        ("single", None),
        ("auto", None),
        ("CH2.enabled", True),
        ("CH1.offset", -0.25),
        ("level", 1.5),
        ("time", 0.001),
    ]:
        device.apply(k, v)
    assert [c.args[0] for c in io.write.call_args_list] == [
        ":RUN",
        ":STOP",
        ":SING",
        ":AUT",
        ":CHAN2:DISP 1",
        ":CHAN1:OFFS -0.25",
        ":TRIG:EDGE:LEV 1.5",
        ":TIM:MAIN:SCAL 0.001",
    ]
    device.close()


def test_reject_unknown_model_and_network(visa):
    _, io, replies = visa
    replies["*IDN?"] = "RIGOL,OTHER,SN,FW"
    with pytest.raises(ValueError):
        scope.Scope(ADDRESS)
    io.close.assert_called_once()
    io.write.assert_not_called()
    with pytest.raises(ValueError):
        scope.Scope("TCPIP0::example::INSTR")


def test_no_channels_and_non_edge(visa):
    _, io, replies = visa
    replies.update({":CHAN1:DISP?": "0", ":TRIG:MODE?": "PULS"})
    device = scope.Scope(ADDRESS)
    f = device.read()
    assert not f.traces and "level" not in f.settings
    device.close()
    io.write.assert_not_called()


@pytest.mark.skipif(
    os.environ.get("DHOLAB_USB_TEST") != "1",
    reason="Requer um Rigol USB com canal ativo",
)
def test_real_usb():
    addresses = scope.discover()
    assert len(addresses) == 1
    device = scope.Scope(addresses[0])
    try:
        for _ in range(3):
            f = device.read()
            assert f.traces
            assert all(len(t.values) == 1000 for t in f.traces.values())
    finally:
        device.close()
