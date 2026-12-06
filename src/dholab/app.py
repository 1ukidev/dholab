import argparse
import math
import sys
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import (
    QIODevice,
    QSaveFile,
    QSettings,
    Qt,
    QThread,
    QTimer,
    Signal,
    Slot,
)
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .controls import Choice, Controls, label, row
from .i18n import LANGUAGES, Language
from .model import fmt
from .plot import COLORS, MINT, Plot
from .worker import Worker

STYLE = """
QWidget {background:#101620;color:#e4ecf6;font-size:13px}
QFrame#panel,QFrame#panel QWidget {background:#171f2b}
QFrame#panel {border:1px solid #2b3747;border-radius:10px}
QLabel#brand {font-size:23px;font-weight:700}
QLabel#heading {font-size:16px;font-weight:650}
QLabel#muted {color:#a2b2c5;font-size:12px}
QLabel#metric {font-size:17px;font-weight:600}
QPushButton,QComboBox,QLineEdit,QFrame#panel QPushButton,QFrame#panel QComboBox,QFrame#panel QLineEdit {
 background:#202b39;border:1px solid #354355;border-radius:6px;padding:6px 9px;min-height:18px}
QPushButton:hover,QFrame#panel QPushButton:hover,QComboBox:hover {border-color:#7393a9;background:#283647}
QPushButton:pressed {background:#344457}
QPushButton#primary {background:#57e2bf;color:#09231f;font-weight:650;border-color:#57e2bf}
QPushButton#primary:hover {background:#82efd4}
QPushButton:disabled,QPushButton#primary:disabled,QFrame#panel QWidget:disabled {color:#738298;border-color:#293442}
QPushButton#primary:disabled {background:#203239}
QFrame#panel QLineEdit:focus {border-color:#57e2bf}
QComboBox QAbstractItemView {selection-background-color:#30555b;selection-color:white;padding:4px}
QCheckBox {spacing:9px}
QCheckBox::indicator {width:16px;height:16px;border:1px solid #617188;border-radius:4px}
QCheckBox::indicator:checked {background:#57e2bf;border:3px solid #294e4b;width:12px;height:12px}
QScrollArea {border:none}
QScrollBar:vertical {background:#151e29;width:9px}
QScrollBar::handle:vertical {background:#415266;min-height:22px;border-radius:4px}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0}
"""


def logo():
    pix = QPixmap(128, 128)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(MINT))
    p.drawRoundedRect(3, 3, 122, 122, 30, 30)
    path = QPainterPath()
    path.moveTo(17, 69)
    for x, y in [(35, 69), (50, 30), (73, 99), (89, 57), (111, 57)]:
        path.lineTo(x, y)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(
        QPen(
            QColor("#102632"),
            10,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
    )
    p.drawPath(path)
    p.end()
    return pix


def button(language, title, fn, tip="", primary=False):
    b = QPushButton()
    language.bind(b.setText, title)
    b.setObjectName("primary" if primary else "")
    if tip:
        language.bind(b.setToolTip, tip)
    b.clicked.connect(lambda checked=False: fn())
    return b


class Window(QMainWindow):
    scan = Signal()
    opening = Signal(str)
    poll = Signal(list, int)
    closing = Signal(str)
    shutdown = Signal()

    def __init__(self, demo=False, *, settings=None):
        super().__init__()
        self.settings = (
            settings if settings is not None else QSettings("DHOLab", "DHOLab")
        )
        self.lang = Language(self.settings.value("language", "en"))
        self.message = ("", {})
        self.setWindowTitle("DHOLab")
        self.setWindowIcon(QIcon(logo()))
        self.resize(1190, 790)
        self.setMinimumSize(900, 600)
        self.frame = None
        self.state = "idle"
        self.pending = []
        self.expected = {}
        self.revision = 0
        self.busy = False
        self.exiting = False
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self.request)
        self.build()
        self.thread = QThread(self)
        self.worker = Worker()
        self.worker.moveToThread(self.thread)
        self.scan.connect(self.worker.scan)
        self.opening.connect(self.worker.connect_device)
        self.poll.connect(self.worker.poll)
        self.closing.connect(self.worker.disconnect_device)
        self.shutdown.connect(self.worker.shutdown)
        self.worker.devices.connect(self.devices)
        self.worker.frame.connect(self.receive)
        self.worker.closed.connect(self.disconnected)
        self.worker.finished.connect(
            self.thread.quit, Qt.ConnectionType.DirectConnection
        )
        self.thread.finished.connect(self.worker.deleteLater)
        self.thread.finished.connect(self.close)
        self.thread.start()
        if demo:
            self.devices([], "")
            self.toggle()
        else:
            self.search()

    def build(self):
        root = QWidget()
        self.setCentralWidget(root)
        box = QVBoxLayout(root)
        box.setContentsMargins(20, 17, 20, 12)
        box.setSpacing(15)
        icon = QLabel()
        icon.setPixmap(
            logo().scaled(
                34,
                34,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        self.language = Choice()
        for code, name in LANGUAGES.items():
            self.language.addItem(name, code)
        self.language.setCurrentIndex(self.language.findData(self.lang.code))
        self.lang.bind(self.language.setAccessibleName, "Language")
        self.lang.bind(self.language.setToolTip, "Language")
        self.language.currentIndexChanged.connect(self.change_language)
        self.device = Choice()
        self.device.setMinimumWidth(214)
        self.lang.bind(self.device.setAccessibleName, "USB instrument or demo")
        self.refresh = button(self.lang, "Scan USB", self.search)
        self.link = button(self.lang, "Connect", self.toggle, primary=True)
        row(
            box,
            icon,
            label("DHOLab", "brand"),
            None,
            self.language,
            self.device,
            self.refresh,
            self.link,
        )
        body = QHBoxLayout()
        body.setSpacing(16)
        box.addLayout(body, 1)
        left = QVBoxLayout()
        left.setSpacing(11)
        body.addLayout(left, 1)
        self.play = button(
            self.lang,
            "Run",
            lambda: self.change("run", None),
            "Start acquisition on the oscilloscope",
            True,
        )
        self.stop = button(
            self.lang,
            "Stop",
            lambda: self.change("stop", None),
            "Stop acquisition on the oscilloscope",
        )
        self.single = button(
            self.lang,
            "Single",
            lambda: self.change("single", None),
            "Capture a single trigger",
        )
        self.auto = button(
            self.lang, "Autoset", self.autoset, "Adjust the oscilloscope to the signal"
        )
        self.csv = button(
            self.lang,
            "Save CSV",
            lambda: self.export("csv"),
            "Export the displayed samples",
        )
        self.png = button(
            self.lang, "Save PNG", lambda: self.export("png"), "Save the DHOLab plot"
        )
        row(
            left, self.play, self.stop, self.single, self.auto, None, self.csv, self.png
        )
        self.state_label = label("Disconnected")
        self.info = label("", "muted")
        row(left, self.state_label, None, self.info)
        self.plot = Plot(self.lang)
        left.addWidget(self.plot, 1)
        self.cursor_text = label("", "muted")
        self.cursor_text.setWordWrap(True)
        self.plot.readout.connect(self.cursor_text.setText)
        left.addWidget(self.cursor_text)
        self.metrics_panel = QFrame()
        self.metrics_panel.setObjectName("panel")
        grid = QGridLayout(self.metrics_panel)
        grid.setContentsMargins(15, 12, 15, 13)
        grid.setVerticalSpacing(8)
        grid.setHorizontalSpacing(18)
        for j, title in enumerate(
            ["Channel", "Peak-to-peak", "RMS", "Mean", "Frequency ≈"]
        ):
            grid.addWidget(label(title, "muted", self.lang), 0, j)
            if j:
                grid.setColumnStretch(j, 1)
        self.metrics = []
        for n, color in enumerate(COLORS, 1):
            cells = [label(f"CH{n}")] + [label("—", "metric") for _ in range(4)]
            cells[0].setStyleSheet(f"color:{color};font-weight:bold")
            for j, cell in enumerate(cells):
                grid.addWidget(cell, n, j)
            self.metrics.append(cells)
        self.lang.bind(
            self.metrics_panel.setToolTip,
            "Measurements use the visible samples. Frequency is estimated from rising crossings.",
        )
        left.addWidget(self.metrics_panel)
        self.controls = Controls(self.lang)
        self.controls.change.connect(self.change)
        self.controls.error.connect(self.notice)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.controls)
        scroll.setFixedWidth(315)
        body.addWidget(scroll)
        self.footer = label("", "muted")
        self.footer.setWordWrap(True)
        self.footer.setTextFormat(Qt.TextFormat.PlainText)
        self.footer.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        box.addWidget(self.footer)

    def change_language(self):
        code = self.language.currentData()
        self.lang.select(code)
        self.settings.setValue("language", code)
        self.settings.sync()
        demo = self.device.findData("demo")
        if demo >= 0:
            self.device.setItemText(demo, self.lang("Demo"))
        self.controls.translate()
        self.plot.describe()
        self.plot.update()
        self.update_status()
        self.show_notice()
        self.enable()

    def notice(self, source, **values):
        self.message = (source, values)
        self.show_notice()

    def show_notice(self):
        source, values = self.message
        if "detail" in values:
            values = values | {"detail": self.lang.detail(values["detail"])}
        text = self.lang(source).format(**values) if values else self.lang(source)
        self.footer.setText(text)
        self.footer.setToolTip(text)

    def enable(self):
        idle = self.state == "idle"
        live = self.state == "live" and self.frame is not None
        self.device.setEnabled(idle)
        self.refresh.setEnabled(idle)
        self.link.setEnabled((idle and self.device.count() > 0) or self.state == "live")
        self.link.setText(
            self.lang("Disconnect" if self.state == "live" else "Connect")
        )
        for w in (self.play, self.stop, self.single, self.auto, self.controls):
            w.setEnabled(live)
        for w in (self.csv, self.png):
            w.setEnabled(bool(live and self.frame.traces))

    def search(self):
        self.state = "scanning"
        self.enable()
        self.notice("Searching for Rigol USB instruments…")
        self.scan.emit()

    @Slot(list, str)
    def devices(self, names, error):
        self.state = "idle"
        self.device.clear()
        for address in names:
            self.device.addItem("USB   ·   " + address.split("::")[3], address)
        self.device.addItem(self.lang("Demo"), "demo")
        if error:
            self.notice("USB scan failed. {detail}", detail=error)
        elif names:
            self.notice("Select the instrument and click Connect.")
        else:
            self.notice(
                "No Rigol USB device found. Check the cable and permissions or try the demo."
            )
        self.clear()

    def clear(self):
        self.frame = None
        self.pending.clear()
        self.expected.clear()
        self.busy = False
        self.timer.stop()
        self.controls.frame = None
        self.plot.show_frame(None)
        self.controls.update_mode()
        self.update_status()
        self.metrics_panel.hide()
        self.enable()

    def toggle(self):
        if self.state == "live":
            self.state = "closing"
            self.timer.stop()
            self.enable()
            self.notice("Disconnecting…")
            self.closing.emit("")
        elif self.state == "idle":
            self.state = "live"
            self.notice("Connecting…")
            self.enable()
            self.opening.emit(self.device.currentData())
            self.request()

    @Slot(str)
    def disconnected(self, error):
        self.state = "idle"
        self.clear()
        if error:
            self.notice(
                "Connection failed. Check the cable and scan again. {detail}",
                detail=error,
            )
        else:
            self.notice("Disconnected from the instrument.")

    def change(self, key, value):
        if self.state != "live" or not self.frame:
            return
        self.pending.append((key, value))
        if value is not None:
            self.expected[key] = value
        self.revision += 1
        self.request()

    def request(self):
        if self.busy or self.state != "live" or self.exiting:
            return
        self.timer.stop()
        self.busy = True
        changes, self.pending = self.pending, []
        self.poll.emit(changes, self.revision)

    @Slot(object, int)
    def receive(self, frame, revision):
        if self.state != "live" or self.exiting:
            return
        self.busy = False
        if revision != self.revision:
            self.request()
            return
        if self.frame is None:
            self.notice(frame.name)
        if self.expected:
            adjusted = False
            for key, wanted in self.expected.items():
                actual = frame.settings.get(key)
                if isinstance(actual, float) and isinstance(wanted, float):
                    adjusted |= not math.isclose(
                        actual, wanted, rel_tol=1e-5, abs_tol=1e-15
                    )
                else:
                    adjusted |= actual != wanted
            self.notice(
                "The instrument adjusted or rejected a value. Check the settings in the panel."
                if adjusted
                else frame.name
            )
            self.expected.clear()
        self.controls.sync(frame, self.frame is None)
        self.frame = frame
        self.plot.show_frame(frame)
        s = frame.settings
        self.update_status()
        self.metrics_panel.setVisible(bool(frame.traces))
        for n, cells in enumerate(self.metrics, 1):
            for cell in cells:
                cell.setVisible(n in frame.traces)
            if n in frame.traces:
                unit = s[f"CH{n}.unit"]
                for cell, value, u in zip(
                    cells[1:],
                    frame.traces[n].metrics(),
                    [unit, unit, unit, "Hz"],
                    strict=True,
                ):
                    cell.setText(fmt(value, u))
        self.enable()
        self.timer.start(80)

    def update_status(self):
        frame = self.frame
        if frame is None:
            self.state_label.setText(self.lang("Disconnected"))
            self.state_label.setStyleSheet("")
            self.info.clear()
            return
        s = frame.settings
        status = {
            "STOP": "Stopped",
            "RUN": "Running",
            "WAIT": "Waiting for trigger",
            "TD": "Triggered",
            "AUTO": "Auto",
        }.get(s["status"], s["status"])
        self.state_label.setText(
            (
                self.lang("Simulation") + "   ·   "
                if self.device.currentData() == "demo"
                else "USB   ·   "
            )
            + self.lang(status)
        )
        color = "#ffcf58" if s["status"] == "STOP" else MINT
        self.state_label.setStyleSheet(f"color:{color};font-weight:600")
        count = len(next(iter(frame.traces.values())).values) if frame.traces else 0
        self.info.setText(
            self.lang("{count} points/channel    ·    {rate} on instrument").format(
                count=count, rate=fmt(s["rate"], "Sa/s")
            )
        )

    def autoset(self):
        if (
            QMessageBox.question(
                self,
                self.lang("Autoset"),
                self.lang(
                    "Autoset may change the channels, timebase and trigger, and disable the Pass/Fail test. Continue?"
                ),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            == QMessageBox.StandardButton.Yes
        ):
            self.change("auto", None)

    def export(self, ext):
        # Freeze before the native dialog starts its nested event loop.
        data = self.frame.csv() if ext == "csv" else self.plot.grab().toImage()
        name = datetime.now().strftime("DHOLab-%Y%m%d-%H%M%S.") + ext
        path, _ = QFileDialog.getSaveFileName(
            self, self.lang("Save capture"), name, f"{ext.upper()} (*.{ext})"
        )
        if not path:
            return
        if not Path(path).suffix:
            path += "." + ext
            if (
                Path(path).exists()
                and QMessageBox.question(self, self.lang("Replace file?"), path)
                != QMessageBox.StandardButton.Yes
            ):
                return
        file = QSaveFile(path)
        ok = file.open(QIODevice.OpenModeFlag.WriteOnly)
        if ok:
            ok = (
                file.write(data) == len(data)
                if ext == "csv"
                else data.save(file, "PNG")
            )
        if ok and file.commit():
            self.notice("Saved to {path}", path=path)
        else:
            file.cancelWriting()
            QMessageBox.warning(self, self.lang("Save failed"), file.errorString())

    def closeEvent(self, event):
        if self.thread.isRunning():
            event.ignore()
            if not self.exiting:
                self.exiting = True
                self.timer.stop()
                self.setEnabled(False)
                self.notice("Disconnecting…")
                self.shutdown.emit()
        else:
            QApplication.removeTranslator(self.lang.qt)
            event.accept()


def main():
    parser = argparse.ArgumentParser(description="DHOLab · Rigol USB")
    parser.add_argument(
        "--demo", action="store_true", help="Open with simulated signals"
    )
    args = parser.parse_args()
    app = QApplication(sys.argv[:1])
    app.setApplicationName("DHOLab")
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    window = Window(args.demo)
    window.show()
    try:
        return app.exec()
    finally:
        if window.thread.isRunning():
            window.shutdown.emit()
            window.thread.wait()
