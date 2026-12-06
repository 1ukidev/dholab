from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .model import fmt, parse, step
from .plot import COLORS


def row(parent, *items):
    layout = QHBoxLayout()
    layout.setSpacing(8)
    for item in items:
        if item is None:
            layout.addStretch()
        else:
            layout.addWidget(item)
    parent.addLayout(layout)
    return layout


def label(text, role="", language=None):
    w = QLabel(text)
    if language is not None:
        language.bind(w.setText, text)
    w.setObjectName(role)
    return w


class Choice(QComboBox):
    def wheelEvent(self, event):
        event.ignore()

    def translate_items(self, language):
        for i in range(self.count()):
            self.setItemText(i, language(self.options[self.itemData(i)]))

    def choices(self, options, value, language):
        options = dict(options)
        if value and value not in options:
            options[value] = value
        if getattr(self, "options", None) != options:
            self.options = options
            self.clear()
            for key, title in options.items():
                self.addItem(language(title), key)
        self.setCurrentIndex(self.findData(value))


class Number(QWidget):
    changed = Signal(float)
    error = Signal(str)

    def __init__(self, language, title, scale=False):
        super().__init__()
        self.scale = scale
        self.unit = ""
        self.value = 1.0
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)
        self.title = label(title, language=language)
        layout.addWidget(self.title)
        layout.addStretch()
        self.edit = QLineEdit()
        language.bind(self.edit.setAccessibleName, title)
        self.edit.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.edit.setFixedWidth(108)
        language.bind(
            self.edit.setToolTip,
            "Enter a value and press Enter. Examples include 500 mV, 0.5 V and 2 us.",
        )
        self.edit.editingFinished.connect(self.commit)
        if scale:
            for delta, symbol in [(-1, "-"), (1, "+")]:
                b = QPushButton(symbol)
                b.setFixedWidth(30)
                language.bind(
                    lambda text, b=b, symbol=symbol: b.setAccessibleName(
                        f"{text} {symbol}"
                    ),
                    title,
                )
                b.clicked.connect(
                    lambda checked=False, d=delta: self.set_value(step(self.value, d))
                )
                layout.addWidget(b)
                if delta < 0:
                    layout.addWidget(self.edit)
        else:
            layout.addWidget(self.edit)

    def sync(self, value, unit, force=False):
        self.value = value
        self.unit = unit
        if force or not self.edit.isModified():
            text = fmt(value, unit, 7)
            if self.edit.text() != text:
                self.edit.setText(text)
            self.edit.setModified(False)

    def set_value(self, value):
        if (self.scale and value <= 0) or abs(value) > 1e12 or 0 < abs(value) < 1e-15:
            self.error.emit("Scale or value out of range.")
            self.sync(self.value, self.unit, True)
            return
        self.sync(value, self.unit, True)
        self.changed.emit(value)

    def commit(self):
        if not self.edit.isModified():
            return
        try:
            self.set_value(parse(self.edit.text(), self.unit))
        except ValueError as exc:
            self.error.emit(str(exc))
            self.sync(self.value, self.unit, True)


class Controls(QFrame):
    change = Signal(str, object)
    error = Signal(str)

    def __init__(self, language):
        super().__init__()
        self.lang = language
        self.setObjectName("panel")
        self.frame = None
        self.channel = 1
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(17, 16, 17, 18)
        self.box.setSpacing(9)
        self.box.addWidget(label("Timebase", "heading", language))
        self.time = self.number("time", "Time/div", True)
        self.delay = self.number("delay", "Horizontal position")
        self.section("Channels")
        self.group = QButtonGroup(self)
        buttons = []
        for i, color in enumerate(COLORS, 1):
            b = QPushButton(f"CH{i}")
            b.setCheckable(True)
            b.setStyleSheet(
                f"QPushButton:checked {{color:{color};border:1px solid {color};background:#212937}}"
            )
            self.group.addButton(b, i)
            b.setVisible(i <= 2)
            buttons.append(b)
        buttons[0].setChecked(True)
        self.group.idClicked.connect(self.select)
        row(self.box, *buttons)
        self.enabled_box = QCheckBox()
        language.bind(self.enabled_box.setText, "Show channel")
        self.enabled_box.clicked.connect(lambda on: self.send(".enabled", on))
        self.box.addWidget(self.enabled_box)
        self.scale = self.number(".scale", "Scale/div", True)
        self.offset = self.number(".offset", "Vertical position")
        self.coupling = self.choice(".coupling", "Coupling")
        self.section("Trigger")
        self.mode = label("—", "muted")
        row(self.box, label("Type", language=language), None, self.mode)
        self.sweep = self.choice("sweep", "Sweep")
        self.source = self.choice("source", "Source")
        self.slope = self.choice("slope", "Edge")
        self.level = self.number("level", "Level")
        self.box.addStretch()

    def section(self, title):
        bar = QFrame()
        bar.setFixedHeight(1)
        bar.setStyleSheet("background:#303b4b;margin:0")
        self.box.addSpacing(5)
        self.box.addWidget(bar)
        self.box.addSpacing(3)
        self.box.addWidget(label(title, "heading", self.lang))

    def number(self, key, title, scale=False):
        w = Number(self.lang, title, scale)
        w.changed.connect(lambda value: self.send(key, value))
        w.error.connect(self.error.emit)
        self.box.addWidget(w)
        return w

    def choice(self, key, title):
        w = Choice()
        w.setMinimumWidth(145)
        self.lang.bind(w.setAccessibleName, title)
        w.activated.connect(lambda i: self.send(key, w.itemData(i)))
        row(self.box, label(title, language=self.lang), None, w)
        return w

    def send(self, key, value):
        self.change.emit(
            (f"CH{self.channel}" if key.startswith(".") else "") + key, value
        )

    def select(self, n):
        self.channel = n
        if self.frame:
            self.sync(self.frame, True)

    def translate(self):
        for choice in (self.coupling, self.sweep, self.source, self.slope):
            choice.translate_items(self.lang)
        self.update_mode()

    def update_mode(self):
        if self.frame is None:
            self.mode.setText("—")
            return
        mode = self.frame.settings["trigger"]
        self.mode.setText(
            self.lang("Edge")
            if mode == "EDGE"
            else self.lang("{mode} · set on scope").format(mode=mode)
        )

    def sync(self, frame, force=False):
        self.frame = frame
        if self.channel > frame.count:
            self.channel = 1
        for i in range(1, 5):
            self.group.button(i).setVisible(i <= frame.count)
            self.group.button(i).setChecked(i == self.channel)
        s = frame.settings
        self.time.sync(s["time"], "s", force)
        self.delay.sync(s["delay"], "s", force)
        k = f"CH{self.channel}."
        self.enabled_box.setChecked(s[k + "enabled"])
        self.scale.sync(s[k + "scale"], s[k + "unit"], force)
        self.offset.sync(s[k + "offset"], s[k + "unit"], force)
        self.coupling.choices(
            {"DC": "DC", "AC": "AC", "GND": "Ground"}, s[k + "coupling"], self.lang
        )
        self.sweep.choices(
            {"AUTO": "Automatic", "NORM": "Normal", "SING": "Single"},
            s["sweep"],
            self.lang,
        )
        edge = s["trigger"] == "EDGE"
        self.update_mode()
        for w in (self.source, self.slope, self.level):
            w.setEnabled(edge)
        if edge:
            sources = {f"CHAN{i}": f"CH{i}" for i in range(1, frame.count + 1)}
            if frame.count == 2:
                sources["EXT"] = "External"
            self.source.choices(sources, s["source"], self.lang)
            self.slope.choices(
                {"POS": "Rising", "NEG": "Falling", "RFAL": "Either"},
                s["slope"],
                self.lang,
            )
            unit = s.get(s["source"].replace("CHAN", "CH") + ".unit", "V")
            self.level.sync(s["level"], unit, force)
