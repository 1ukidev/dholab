import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QPoint, QSettings, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog

from dholab.app import STYLE, Window


def until(condition):
    end = time.monotonic() + 5
    while not condition():
        assert time.monotonic() < end, "Tempo esgotado aguardando a interface"
        QApplication.processEvents()
        time.sleep(0.005)


@pytest.fixture
def window(tmp_path):
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    w = Window(True, settings=settings)
    w.show()
    try:
        until(lambda: w.frame is not None)
        yield w
    finally:
        w.close()
        until(lambda: not w.thread.isRunning())
        app.processEvents()


def test_demo_controls_and_cursors(window):
    w = window
    w.stop.click()
    until(lambda: w.frame.settings["status"] == "STOP")
    w.controls.group.button(2).click()
    w.controls.enabled_box.click()
    until(lambda: 2 not in w.frame.traces)
    edit = w.controls.time.edit
    edit.selectAll()
    QTest.keyClicks(edit, "1 ms")
    QTest.keyClick(edit, Qt.Key.Key_Return)
    until(lambda: w.frame.settings["time"] == 0.001)
    for x in (130, 340):
        QTest.mouseClick(w.plot, Qt.MouseButton.LeftButton, pos=QPoint(x, 150))
    assert "1/Δt" in w.cursor_text.text()
    w.link.click()
    until(lambda: w.state == "idle")
    assert not w.csv.isEnabled()
    w.link.click()
    until(lambda: w.frame is not None)
    assert len(w.frame.traces) == 2


def test_exports(window, tmp_path, monkeypatch):
    for ext in ("csv", "png"):
        path = tmp_path / f"trace.{ext}"
        monkeypatch.setattr(
            QFileDialog, "getSaveFileName", lambda *args, p=path: (str(p), "")
        )
        window.export(ext)
        assert path.is_file()
    assert len((tmp_path / "trace.csv").read_text().splitlines()) == 1001
    assert not QImage(str(tmp_path / "trace.png")).isNull()


def test_disconnect_after_io_error(window, monkeypatch):
    def fail(self):
        raise OSError("cabo removido")

    monkeypatch.setattr("dholab.demo.Demo.read", fail)
    until(lambda: window.state == "idle")
    assert "cabo removido" in window.footer.text()
    assert window.refresh.isEnabled() and window.frame is None


def test_language_switch_preserves_session(window):
    w = window
    assert w.language.currentData() == "en"
    assert w.link.text() == "Disconnect"
    assert w.controls.slope.currentText() == "Rising"
    w.controls.group.button(2).click()
    QTest.mouseClick(w.plot, Qt.MouseButton.LeftButton, pos=QPoint(150, 150))
    marks = w.plot.marks.copy()
    revision = w.revision
    before = w.frame
    w.language.setCurrentIndex(w.language.findData("pt"))
    assert w.link.text() == "Desconectar"
    assert w.device.currentText() == "Demonstração"
    assert w.controls.slope.currentText() == "Subida"
    assert w.controls.slope.currentData() == "POS"
    assert w.controls.sweep.currentText() == "Automática"
    assert w.controls.time.edit.accessibleName() == "Tempo/div"
    assert "pressione Enter" in w.controls.time.edit.toolTip()
    assert w.cursor_text.text().startswith("Clique no segundo ponto")
    assert "Sinais simulados" in w.footer.text()
    until(lambda: w.frame is not before)
    assert "Em aquisição" in w.state_label.text()
    assert "pontos/canal" in w.info.text()
    assert w.plot.marks == marks
    assert w.controls.channel == 2
    assert w.revision == revision
    w.language.setCurrentIndex(w.language.findData("en"))
    assert w.controls.slope.currentText() == "Rising"
    assert w.cursor_text.text().startswith("Click the second point")
    assert "Running" in w.state_label.text()


def test_language_survives_restart(window):
    w = window
    file = w.settings.fileName()
    w.language.setCurrentIndex(w.language.findData("pt"))
    w.close()
    until(lambda: not w.thread.isRunning())
    other = Window(True, settings=QSettings(file, QSettings.Format.IniFormat))
    try:
        until(lambda: other.frame is not None)
        assert other.language.currentData() == "pt"
        assert other.play.text() == "Iniciar"
        assert other.controls.enabled_box.text() == "Exibir canal"
        assert other.controls.slope.currentText() == "Subida"
    finally:
        other.close()
        until(lambda: not other.thread.isRunning())


def test_translate_disconnected_errors(window, monkeypatch):
    def fail(self):
        raise ValueError("Unsupported model: RIGOL TEST")

    monkeypatch.setattr("dholab.demo.Demo.read", fail)
    until(lambda: window.state == "idle")
    assert "Connection failed" in window.footer.text()
    window.language.setCurrentIndex(window.language.findData("pt"))
    assert window.link.text() == "Conectar"
    assert window.state_label.text() == "Desconectado"
    assert "Modelo sem suporte: RIGOL TEST" in window.footer.text()
    window.language.setCurrentIndex(window.language.findData("en"))
    assert "Unsupported model: RIGOL TEST" in window.footer.text()


def test_usb_language_switch(tmp_path):
    if os.environ.get("DHOLAB_USB_TEST") != "1":
        pytest.skip("Requires a connected Rigol USB scope")
    app = QApplication.instance() or QApplication([])
    w = Window(
        settings=QSettings(str(tmp_path / "usb.ini"), QSettings.Format.IniFormat)
    )
    try:
        until(lambda: w.state == "idle")
        assert w.device.currentData().startswith("USB")
        w.link.click()
        until(lambda: w.frame is not None)
        name = w.frame.name
        for code, title in [("pt", "Desconectar"), ("en", "Disconnect")]:
            previous = w.frame
            w.language.setCurrentIndex(w.language.findData(code))
            until(lambda previous=previous: w.frame is not previous)
            assert w.frame.name == name and w.frame.traces
            assert w.link.text() == title
            assert w.revision == 0
        w.link.click()
        until(lambda: w.state == "idle")
        assert w.footer.text() == "Disconnected from the instrument."
    finally:
        w.close()
        until(lambda: not w.thread.isRunning())
        app.processEvents()
