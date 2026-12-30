"""Offline checks with isolated settings and temporary videos."""

import os, tempfile, unittest
from unittest.mock import patch
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import main
from video import Feed
import av


class Review(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = main.QApplication.instance() or main.QApplication([])

    def test_history_pages_and_filter(self):
        with (
            tempfile.TemporaryDirectory() as dest,
            patch.object(main, "VIDEOS", Path(dest)),
            patch.object(main, "load", return_value=[]),
        ):
            window = main.Home()
            self.addCleanup(window.close)
            window.files = [
                Path(dest) / "a" / f"2026-12-30_12-33-22_{i:06d}.mkv"
                for i in range(405)
            ]
            window.filter_history()
            self.assertEqual(window.list.count(), 200)
            window.more_files()
            self.assertEqual(window.list.count(), 400)
            window.more_files()
            self.assertEqual(window.list.count(), 405)
            window.date.setText("2026-11")
            self.assertEqual(window.list.count(), 0)

    def test_onvif_and_video_host(self):
        dialog = main.Setup(None)
        dialog.device.setCurrentText("192.168.1.2:8899")
        dialog.check_host("rtsp://192.168.1.2:554/main")
        with self.assertRaises(ValueError):
            dialog.check_host("rtsp://192.168.1.3/main")
        dialog.close()

    def test_no_stale_preview(self):
        f = Feed({"url": "rtsp://127.0.0.1/"})
        f.image = main.QPixmap(160, 90).toImage()
        f.active = True
        p = main.Player(None, {"name": "Simulador"}, live=f)
        p.refresh()
        self.assertFalse(p.pic.pixmap().isNull())
        f.active = False
        f.state = "Sem vídeo"
        p.refresh()
        self.assertEqual(p.pic.text(), "Sem vídeo")
        p.close()

    def test_auth_and_port(self):
        f = Feed({"url": "rtsp://127.0.0.1:4012/"})
        with patch.object(f, "read", side_effect=ConnectionError("localhost:4012")):
            f.run()
        self.assertNotEqual(f.state, "Acesso negado")
        with patch.object(
            f, "read", side_effect=av.error.HTTPUnauthorizedError(401, "401")
        ):
            f.run()
        self.assertEqual(f.state, "Acesso negado")

    def test_low_space(self):
        from video import Recorder
        from types import SimpleNamespace

        with (
            tempfile.TemporaryDirectory() as dest,
            patch("video.shutil.disk_usage", return_value=SimpleNamespace(free=100)),
        ):
            r = Recorder(Path(dest))
            with self.assertRaises(OSError):
                r.write(SimpleNamespace(pts=0, is_keyframe=True))
            self.assertIsNone(r.output)
