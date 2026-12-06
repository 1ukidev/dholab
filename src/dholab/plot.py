from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from .model import Frame, fmt

COLORS = ("#ffcf58", "#51d6ff", "#ff82b8", "#a793ff")
MINT = "#57e2bf"
MUTED = "#98aabd"
CENTER = Qt.AlignmentFlag.AlignCenter


class Plot(QWidget):
    readout = Signal(str)
    frame: Frame | None = None
    hover = None

    def __init__(self, language):
        super().__init__()
        self.lang = language
        self.marks = []
        self.setMinimumSize(390, 260)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)

    def area(self):
        return QRectF(35, 49, self.width() - 59, self.height() - 87)

    def show_frame(self, frame):
        self.frame = frame
        if not frame:
            self.marks.clear()
            self.hover = None
        self.describe()
        self.update()

    def mouseMoveEvent(self, event):
        r = self.area()
        self.hover = (
            (event.position().x() - r.left()) / r.width()
            if r.contains(event.position())
            else None
        )
        self.describe()
        self.update()

    def leaveEvent(self, event):
        self.hover = None
        self.describe()
        self.update()

    def mousePressEvent(self, event):
        self.mouseMoveEvent(event)
        if event.button() == Qt.MouseButton.RightButton:
            self.marks.clear()
        elif self.frame and self.hover is not None:
            if len(self.marks) == 2:
                self.marks.clear()
            self.marks.append(self.hover)
        self.describe()
        self.update()

    def describe(self):
        f = self.frame
        parts = []
        if f and len(self.marks) == 2:
            dt = abs(self.marks[1] - self.marks[0]) * 10 * f.settings["time"]
            parts.extend(
                ["Δt " + fmt(dt, "s"), "1/Δt " + fmt(1 / dt if dt else None, "Hz")]
            )
        elif f and self.marks:
            parts.append(self.lang("Click the second point"))
        if f and self.hover is not None:
            t = f.settings["delay"] + (self.hover - 0.5) * 10 * f.settings["time"]
            parts.append(fmt(t, "s"))
            for n, trace in f.traces.items():
                i = round((t - trace.start) / trace.dt)
                if 0 <= i < len(trace.values):
                    parts.append(
                        f"CH{n} " + fmt(trace.values[i], f.settings[f"CH{n}.unit"])
                    )
        self.readout.emit(
            "    ·    ".join(parts)
            or self.lang("Click two points to measure Δt   ·   Right-click to clear")
        )

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#0c121c"))
        r = self.area()

        def line(x, y, x2, y2, color, width=1):
            p.setPen(QPen(QColor(color), width))
            p.drawLine(QPointF(x, y), QPointF(x2, y2))

        for i in range(11):
            x = r.left() + r.width() * i / 10
            line(x, r.top(), x, r.bottom(), "#435368" if i == 5 else "#243141")
        for i in range(9):
            y = r.top() + r.height() * i / 8
            line(r.left(), y, r.right(), y, "#435368" if i == 4 else "#243141")
        for i in range(51):
            x = r.left() + r.width() * i / 50
            line(x, r.center().y() - 2, x, r.center().y() + 2, "#536176")
        f = self.frame
        if not f or not f.traces:
            p.setPen(QColor("#e2eaf5"))
            msg = (
                "Enable a channel to view its waveform"
                if f
                else "Connect a Rigol over USB or select Demo"
            )
            p.fillRect(
                r.center().x() - min(210, r.width() / 2),
                r.center().y() - 27,
                min(420, r.width()),
                54,
                QColor("#121c29"),
            )
            p.drawText(r, CENTER | Qt.TextFlag.TextWordWrap, self.lang(msg))
            return
        s = f.settings
        span = 10 * s["time"]
        start = s["delay"] - span / 2

        def px(t):
            return r.left() + (t - start) / span * r.width()

        p.setPen(QColor(MUTED))
        for i in range(1, 10, 2):
            x = r.left() + i * r.width() / 10
            p.drawText(
                QRectF(x - 55, r.bottom() + 6, 110, 22),
                CENTER,
                fmt(start + span * i / 10, "s", 3),
            )
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if r.left() <= px(0) <= r.right():
            x = px(0)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(MINT))
            p.drawPolygon(
                QPolygonF(
                    [
                        QPointF(x - 5, r.top() - 7),
                        QPointF(x + 5, r.top() - 7),
                        QPointF(x, r.top() + 1),
                    ]
                )
            )
            p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QColor(MUTED))
        p.drawText(
            QRectF(0, 9, r.right(), 24),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            fmt(s["time"], "s") + "/div",
        )
        left = 17
        for n, trace in f.traces.items():
            key = f"CH{n}."
            scale = s[key + "scale"]
            zero = r.center().y() - s[key + "offset"] * r.height() / (8 * scale)
            color = QColor(COLORS[n - 1])
            p.setPen(color)
            label = f"CH{n}   {fmt(scale, s[key + 'unit'], 3)}/div"
            p.drawText(left, 26, label)
            left += p.fontMetrics().horizontalAdvance(label) + 23
            if r.top() <= zero <= r.bottom():
                p.drawText(QRectF(1, zero - 10, 24, 20), CENTER, str(n))
                line(23, zero, 32, zero, color, 2)
            if s.get("source") == f"CHAN{n}":
                level = zero - s["level"] * r.height() / (8 * scale)
                if r.top() <= level <= r.bottom():
                    p.setPen(QColor(MINT))
                    p.drawText(QRectF(r.right() + 3, level - 10, 19, 20), CENTER, "T")
                    line(r.right() - 7, level, r.right() + 3, level, MINT, 2)
                    p.setPen(color)
            path = QPainterPath()
            for i, v in enumerate(trace.values):
                x = px(trace.start + i * trace.dt)
                y = zero - v * r.height() / (8 * scale)
                (path.lineTo if i else path.moveTo)(x, y)
            p.save()
            p.setClipRect(r)
            p.setPen(QPen(color, 1.65))
            p.drawPath(path)
            p.restore()
        for i, mark in enumerate(self.marks):
            x = r.left() + r.width() * mark
            line(x, r.top(), x, r.bottom(), MINT)
            p.drawText(QRectF(x - 10, r.top() + 3, 20, 20), CENTER, "AB"[i])
        if self.hover is not None:
            x = r.left() + r.width() * self.hover
            line(x, r.top(), x, r.bottom(), "#788999")
