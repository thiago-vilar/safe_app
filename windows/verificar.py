"""Offline smoke test run on the target PC before finalizing installation."""
from PySide6.QtGui import QImageWriter
from main import QApplication, CSS, Setup, Archive, MobileDialog
from mobile import certificate
from storage import protect
import av

app = QApplication([])
app.setStyleSheet(CSS)
dialog = Setup(None)
assert dialog.mode.count() == 2
assert b'jpeg' in [bytes(x) for x in QImageWriter.supportedImageFormats()]
assert protect(protect(b'check', True), False) == b'check'
assert certificate('127.0.0.1')[1]
for name in ('h264', 'hevc', 'mjpeg'):
    av.Codec(name, 'r')
