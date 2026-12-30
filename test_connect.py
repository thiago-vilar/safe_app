import unittest, tempfile, time, os
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import main
import devices
import test_safe


class ConnectTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = main.QApplication.instance() or main.QApplication([])
        test_safe.Tests.setUpClass()

    @classmethod
    def tearDownClass(cls):
        test_safe.Tests.tearDownClass()

    def wait(self, condition):
        end = time.monotonic() + 6
        while not condition() and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.01)
        self.assertTrue(condition())

    def test_device(self):
        msg = b"<Envelope><ProbeMatch><Scopes>onvif://www.onvif.org/name/Front_Door</Scopes><XAddrs>http://0.0.0.0:8080/onvif/device_service</XAddrs></ProbeMatch></Envelope>"
        self.assertEqual(
            list(devices.parse_announcements(msg, "192.168.1.2")),
            [("http://192.168.1.2:8080/onvif/device_service", "Front Door")],
        )

    def test_brand(self):
        ip = "192.168.1.10"
        self.assertEqual(
            devices.camera_url("V380", ip), "rtsp://192.168.1.10:554/live/ch00_1"
        )
        self.assertTrue(devices.camera_url("Yoosee", ip, True).endswith("/onvif2"))
        with self.assertRaises(ValueError):
            devices.camera_url("V380", "example.com")

    def test_grouping(self):
        self.assertEqual(
            devices.preferred(
                [
                    ("sub", "a", "channel1", 100),
                    ("main", "b", "channel1", 500),
                    ("garden", "c", "channel2", 300),
                ]
            ),
            [("main", "b"), ("garden", "c")],
        )

    def test_startup_and_batch(self):
        url = test_safe.Tests.url

        def discovery(ips, emit):
            emit("http://192.168.1.20/onvif/device_service", "NVR")

        with (
            tempfile.TemporaryDirectory() as d,
            patch.object(main, "load", return_value=[]),
            patch.object(main, "save") as save,
            patch.object(main, "VIDEOS", Path(d)),
            patch.object(main, "nearby", side_effect=discovery),
            patch.object(
                main.Camera,
                "list_sources",
                return_value=[("A", url + "1"), ("B", url + "2"), ("B", url + "2")],
            ) as query,
        ):
            w = main.Home()
            try:
                panel = w.empty
                self.wait(lambda: not panel.scan_running)
                self.assertEqual(panel.address.text(), "192.168.1.20")
                query.assert_not_called()
                panel.go.click()
                self.wait(lambda: not panel.busy)
                self.assertEqual(len(w.tiles), 2)
                save.assert_called_once()
                self.assertEqual(w.stack.currentIndex(), 0)
            finally:
                w.close()

    def test_failed_video_not_saved(self):
        with (
            tempfile.TemporaryDirectory() as d,
            patch.object(main, "load", return_value=[]),
            patch.object(main, "save") as save,
            patch.object(main, "VIDEOS", Path(d)),
            patch.object(main, "nearby", return_value=0),
            patch.object(main.Feed, "read", side_effect=ValueError),
        ):
            w = main.Home()
            try:
                p = w.empty
                p.mode.setCurrentIndex(1)
                p.address.setText("192.168.1.4")
                p.go.click()
                self.wait(lambda: not p.busy)
                save.assert_not_called()
                self.assertIn("Sem imagem", p.msg.text())
            finally:
                w.close()
