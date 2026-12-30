import ipaddress
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import main
from devices import router_routes, client_addresses


class Network(unittest.TestCase):
    def test_routes(self):
        table = """Destino Máscara Gateway Interface Métrica
        0.0.0.0 0.0.0.0 192.168.3.1 192.168.3.9 25
        0.0.0.0 0.0.0.0 10.0.0.1 10.0.0.4 10
        0.0.0.0 0.0.0.0 8.8.8.8 10.0.0.4 1"""
        self.assertEqual(router_routes(table, ["10.0.0.4"]), [(10, "10.0.0.1", "10.0.0.4")])

    def test_import(self):
        self.assertEqual(client_addresses("TV,10.0.0.5 10.0.0.5 10.0.0.0 10.0.0.255 10.0.0.1 10.0.3.4 8.8.8.8",
            [ipaddress.ip_network("10.0.0.0/24")], {"10.0.0.1"}), ["10.0.0.5"])

    def test_flow(self):
        app = main.QApplication.instance() or main.QApplication([])
        with (tempfile.TemporaryDirectory() as d, patch.object(main, "VIDEOS", Path(d)),
              patch.object(main, "load", return_value=[]), patch.object(main.Connect, "scan"),
              patch.object(main.QDesktopServices, "openUrl", return_value=True) as browser,
              patch.object(main, "Camera") as cam, patch.object(main, "Feed") as feed):
            w = main.Home()
            try:
                p = w.empty
                w.show()
                app.processEvents()
                p.networks = [ipaddress.ip_network("192.168.3.0/24")]
                p.ips = ["192.168.3.9"]
                p.inbox.put(("network", ([(10, "192.168.3.1", p.ips[0])], ["192.168.3.4", "192.168.3.1", p.ips[0]])))
                p.inbox.put(("done", True))
                p.poll()
                self.assertEqual(p.devices.count(), 1)
                self.assertTrue(p.pw.isHidden())
                self.assertEqual(p.address.text(), "")
                p.router_btn.click()
                self.assertEqual(browser.call_args.args[0].host(), "192.168.3.1")
                p.devices.setCurrentRow(0)
                self.assertFalse(p.pw.isHidden())
                p.pw.setText("demo")
                with patch.object(main.QInputDialog, "getMultiLineText", return_value=("192.168.3.4 192.168.3.8", True)):
                    p.import_btn.click()
                p.devices.setCurrentRow(1)
                self.assertFalse(p.pw.text())
                cam.assert_not_called()
                feed.assert_not_called()
                p.mode.setCurrentIndex(3)
                p.stream.setText("rtsp://8.8.8.8/live")
                self.assertTrue(p.go.isHidden())
                p.stream.setText("rtsp://192.168.3.8/live")
                with patch.object(p, "begin") as begin:
                    p.go.click()
                    self.assertEqual(begin.call_args.args[0][0][1], p.stream.text())
            finally:
                w.close()
