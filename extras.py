"""Session-only window input and local recording for decoded inputs."""
import os
import time
import queue
import shutil
from datetime import datetime
from fractions import Fraction

import av
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from video import Feed


class LocalWriter:
    def __init__(self, feed):
        self.feed = feed
        self.out = None

    def finish(self):
        if not self.out:
            return
        out, self.out = self.out, None
        self.feed.recording = False
        try:
            for packet in self.stream.encode(None):
                out.mux(packet)
        finally:
            out.close()
        os.replace(self.path, self.path.with_suffix(""))

    def write(self, frame):
        f = self.feed
        now = time.monotonic()
        try:
            if not f.record or not f.folder:
                self.finish()
                return
            if self.out and now - self.start >= 60:
                self.finish()
            if not self.out:
                f.folder.mkdir(exist_ok=True, parents=True)
                if shutil.disk_usage(f.folder).free < 2_000_000_000:
                    raise OSError
                self.path = f.folder / datetime.now().strftime("%Y-%m-%d_%H-%M-%S_%f.mkv.part")
                self.out = av.open(str(self.path), "w", format="matroska")
                self.stream = self.out.add_stream("libx264", rate=15)
                self.stream.cctx.width = frame.width & ~1
                self.stream.cctx.height = frame.height & ~1
                self.stream.cctx.pix_fmt = "yuv420p"
                self.stream.cctx.options = {"preset": "veryfast", "crf": "23", "tune": "zerolatency"}
                self.start, self.last = now, -1
            tick = round((now - self.start) * 15)
            if tick <= self.last:
                return
            self.last = tick
            rgb = frame.reformat(width=self.stream.cctx.width, height=self.stream.cctx.height, format="yuv420p")
            rgb.pts, rgb.time_base = tick, Fraction(1, 15)
            for packet in self.stream.encode(rgb):
                self.out.mux(packet)
            f.recording = True
        except Exception:
            f.error = "Falha ao gravar. Confira o disco e o codec."
            f.record = f.recording = False
            if self.out:
                out, self.out = self.out, None
                out.close()


def native(feed):
    from v380 import frames, CameraError
    from urllib.parse import urlsplit
    cfg = feed.source
    decoder = av.CodecContext.create("h264", "r")
    writer = LocalWriter(feed)
    last = time.monotonic()
    try:
        for data in frames(urlsplit(cfg["url"]).hostname, cfg["v380"], cfg["user"],
                           cfg["pw"], cfg["low"], feed.stop):
            if time.monotonic() - last > 16:
                raise CameraError("V380 • sem quadro H.264 válido.")
            try:
                pictures = decoder.decode(av.Packet(data))
            except av.error.InvalidDataError:
                continue
            for picture in pictures:
                if picture.is_corrupt:
                    continue
                last = time.monotonic()
                feed._publish(picture)
                writer.write(picture)
    finally:
        writer.finish()


def from_image(image):
    if image.isNull() or image.width() < 2 or image.height() < 2:
        raise ValueError()
    if max(image.width(), image.height()) > 1600:
        image = image.scaled(1600, 1600, Qt.KeepAspectRatio)
    image = image.convertToFormat(QImage.Format_RGB888)
    frame = av.VideoFrame(image.width(), image.height(), "rgb24")
    plane = frame.planes[0]
    src, dest = memoryview(image.constBits()), memoryview(plane)
    width, pitch, stride = image.width() * 3, image.bytesPerLine(), plane.line_size
    if pitch == stride:
        dest[:] = src
    else:
        for i in range(image.height()):
            dest[i*stride:i*stride+width] = src[i*pitch:i*pitch+width]
    return frame


class WindowFeed(Feed):
    def __init__(self, source, folder, capture):
        super().__init__(source, folder)
        self.capture = capture
        self.pending = queue.Queue(1)
        self.state = "Aguardando janela…"
        self.next_frame = 0

    def receive(self, frame):
        now = time.monotonic()
        if self.stop.is_set() or self.pending.full() or now < self.next_frame:
            return
        self.next_frame = now + .09
        image = frame.toImage()
        if not image.isNull():
            self.pending.put_nowait(image.copy())

    def run(self):
        writer = LocalWriter(self)
        last = time.monotonic()
        try:
            while not self.stop.is_set():
                try:
                    image = self.pending.get(timeout=.25)
                except queue.Empty:
                    if time.monotonic() - last > 3:
                        self.active = False
                        self.image = self.mobile_jpeg = None
                        self.state = "Sem novos quadros. Verifique a janela original."
                        writer.finish()
                    elif not self.record:
                        writer.finish()
                    continue
                frame = from_image(image)
                self._publish(frame)
                self.state = f"{frame.width} × {frame.height}"
                writer.write(frame)
                last = time.monotonic()
        except Exception:
            self.state = "Falha ao ler a janela. Adicione a janela novamente."
        finally:
            self.active = False
            self.mobile_jpeg = self.image = None
            writer.finish()
