"""Serial USB ownership. The GUI requests the next frame only after delivery."""

from PySide6.QtCore import QObject, Signal, Slot

from .demo import Demo
from .scope import Scope, discover


class Worker(QObject):
    devices = Signal(list, str)
    frame = Signal(object, int)
    closed = Signal(str)
    finished = Signal()
    scope = None

    @Slot()
    def scan(self):
        try:
            self.devices.emit(discover(), "")
        except Exception as exc:
            self.devices.emit([], str(exc))

    @Slot(str)
    def connect_device(self, address):
        try:
            self.scope = Demo() if address == "demo" else Scope(address)
        except Exception as exc:
            self.disconnect_device(str(exc))

    @Slot(list, int)
    def poll(self, changes, revision):
        if self.scope is None:
            return
        try:
            for key, value in changes:
                self.scope.apply(key, value)
            self.frame.emit(self.scope.read(), revision)
        except Exception as exc:
            self.disconnect_device(str(exc))

    @Slot(str)
    def disconnect_device(self, error=""):
        try:
            if self.scope:
                self.scope.close()
        except Exception as exc:
            error = f"{error}\nCould not close the USB connection: {exc}".strip()
        self.scope = None
        self.closed.emit(error)

    @Slot()
    def shutdown(self):
        self.disconnect_device()
        self.finished.emit()
