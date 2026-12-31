import ipaddress
import os
import struct
import tempfile
import threading
import time
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch, MagicMock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import av
from PySide6.QtGui import QImage
from PySide6.QtMultimedia import QVideoFrame
import main
import extras
import v380
from window_input import WindowPicker


class Socket:
    def __init__(self, data):
        self.data = data
        self.sent = []
    def __enter__(self):
        return self
    def __exit__(self, *args):
        pass
    def recv(self, size):
        n = min(7, size)
        part, self.data = self.data[:n], self.data[n:]
        return part
    def settimeout(self, seconds):
        pass
    def sendall(self, packet):
        self.sent.append(packet)


def response(code=1001):
    return Socket(struct.pack("<II5xI", 1168, code, 123))


def video_socket():
    encoder = av.CodecContext.create("libx264", "w")
    encoder.width = 160
    encoder.height = 120
    encoder.pix_fmt = "yuv420p"
    encoder.options = {"preset":"ultrafast", "tune":"zerolatency"}
    encoder.time_base = extras.Fraction(1, 15)
    data = struct.pack("<Ii", 401, 1001).ljust(412, b"\0")
    for n in range(6):
        image = QImage(160,120,QImage.Format_RGB888)
        image.fill(0xff0055)
        frame = extras.from_image(image)
        frame.pts = n
        for packet in encoder.encode(frame):
            source = bytes(packet)
            fragments = [source[i:i+300] for i in range(0,len(source),300)]
            for i, frag in enumerate(fragments):
                data += struct.pack("<BBxHHH3x",127,int(not packet.is_keyframe),
                                    len(fragments), i,len(frag)) + frag
    return Socket(data)


class SourceTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = main.QApplication.instance() or main.QApplication([])

    def test_announcement(self):
        msg = b"^".join([b"NVDEVRESULT",b"1",b"mac",b"192.168.7.21"]+[b""]*8+[b"123456"])
        nets = [ipaddress.ip_network("192.168.7.0/24")]
        self.assertEqual(v380.announcement(msg,"192.168.7.21",nets),("192.168.7.21","123456"))
        self.assertIsNone(v380.announcement(msg,"192.168.7.22",nets))
        self.assertIsNone(v380.announcement(msg,"192.168.7.21",[]))

    def test_unauthorized_stops(self):
        with patch.object(v380.socket,"create_connection", return_value=response(1012)) as conn:
            with self.assertRaisesRegex(v380.CameraError, "recusado"):
                next(v380.frames("192.168.7.21","123456","test","sample",False,threading.Event()))
            self.assertEqual(conn.call_count,1)

    def test_image_and_mkv(self):
        auth, video = response(), video_socket()
        with tempfile.TemporaryDirectory() as d, patch.object(v380.socket,"create_connection", side_effect=[auth, video]):
            f = main.Feed(dict(url="v380://192.168.7.21/123456", v380="123456", low=False,
                               record=True, user="test", pw="sample"),Path(d))
            f.mobile_enabled.set()
            with self.assertRaisesRegex(v380.CameraError, "encerrou"):
                f.read()
            self.assertEqual(f.image.width(),160)
            self.assertTrue(f.mobile_jpeg)
            self.assertEqual(len(auth.sent[0]),256)
            self.assertNotIn(b"sample",auth.sent[0])
            self.assertEqual([struct.unpack_from("<I",p)[0] for p in video.sent],[301,303])
            with av.open(str(next(Path(d).glob("*.mkv")))) as output:
                self.assertEqual(next(output.decode(video=0)).height,120)

    def test_window_frames(self):
        with tempfile.TemporaryDirectory() as d:
            f = extras.WindowFeed(dict(record=True),Path(d),None)
            image = QImage(319,221,QImage.Format_RGBA8888)
            image.fill(0xff11aabb)
            f.start()
            f.receive(QVideoFrame(image))
            end = time.monotonic()+3
            while not f.recording and time.monotonic()<end:
                time.sleep(.02)
            self.assertTrue(f.active)
            f.stop.set()
            f.join(4)
            self.assertFalse(f.is_alive())
            with av.open(str(next(Path(d).glob("*.mkv")))) as out:
                self.assertEqual(next(out.decode(video=0)).width,318)

    def test_selection_and_privacy(self):
        with (tempfile.TemporaryDirectory() as d, patch.object(main, "load", return_value=[]),
              patch.object(main, "VIDEOS",Path(d)), patch.object(main.Connect,"scan"),
              patch.object(main,"save") as save, patch.object(main, "Feed") as feed):
            home = main.Home()
            p = home.empty
            p.inbox.put(("v380",("192.168.7.21","123456")))
            p.inbox.put(("network",([],[])))
            p.inbox.put(("done",True))
            p.poll()
            self.assertEqual(p.ident.text(),"123456")
            self.assertEqual(p.mode.currentIndex(),4)
            feed.assert_not_called()
            picker = WindowPicker(home)
            self.assertFalse(picker.add.isEnabled())
            picker.clear_capture()
            picker.deleteLater()
            home.items.append(dict(capture=MagicMock(),id="x",url="window:x"))
            home.persist()
            save.assert_called_once_with([])
            home.close()

    def test_yoosee_port(self):
        with (tempfile.TemporaryDirectory() as d, patch.object(main, "load", return_value=[]),
              patch.object(main, "VIDEOS",Path(d)), patch.object(main.Connect,"scan"),
              patch.object(main, "Camera") as cam):
            home = main.Home()
            p = home.empty
            cam.return_value.list_sources.return_value = []
            p.mode.setCurrentIndex(5)
            p.address.setText("192.168.7.21")
            p.go.click()
            until = time.monotonic()+2
            while p.busy and time.monotonic() < until:
                self.app.processEvents()
                time.sleep(.01)
            cam.assert_called_once_with("http://192.168.7.21:5000/onvif/device_service","","")
            self.assertFalse(p.busy)
            home.close()

    def test_window_handoff(self):
        from window_input import Capture
        with (tempfile.TemporaryDirectory() as d, patch.object(main, "load", return_value=[]),
              patch.object(main, "VIDEOS",Path(d)), patch.object(main.Connect,"scan")):
            home = main.Home()
            picker = WindowPicker(home)
            cap = picker.capture = Capture(picker)
            cap.sink.videoFrameChanged.connect(picker.display)
            image = QImage(240,160,QImage.Format_RGB888)
            image.fill(0xff112233)
            cap.sink.setVideoFrame(QVideoFrame(image))
            self.app.processEvents()
            self.assertTrue(picker.add.isEnabled())
            source = picker.take(home)
            home.items.append(source)
            home.layout_tiles()
            feed = home.tiles[source["id"]].feed
            cap.sink.setVideoFrame(QVideoFrame(image))
            until = time.monotonic()+2
            while not feed.active and time.monotonic() < until:
                self.app.processEvents()
                time.sleep(.01)
            self.assertTrue(feed.active)
            home.close()
            feed.join(2)
            self.assertFalse(feed.is_alive())
