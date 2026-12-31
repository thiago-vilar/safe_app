import ipaddress
import time
import devices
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
              patch.object(main, "router_page", return_value="http://192.168.3.1/"),
              patch.object(main, "camera_check", return_value=("auth", {80:"",5000:""})) as check,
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
                self.wait_for(p, lambda: browser.called)
                self.assertEqual(browser.call_args.args[0].toString(), "http://192.168.3.1/")
                p.yoosee.click()
                p.devices.setCurrentRow(0)
                self.wait_for(p, lambda: p.last_check)
                check.assert_called_once_with("192.168.3.4")
                self.assertIn("RTSP exige acesso", p.diagnosis.text())
                self.assertEqual(p.mode.currentIndex(), 2)
                self.assertFalse(p.pw.isHidden())
                p.pw.setText("demo")
                with patch.object(main.QInputDialog, "getMultiLineText", return_value=("192.168.3.4 192.168.3.8", True)):
                    p.import_btn.click()
                p.devices.setCurrentRow(1)
                self.wait_for(p, lambda: p.last_check)
                self.assertFalse(p.pw.text())
                self.assertEqual(p.mode.currentIndex(), 2)
                browser.assert_called_once()
                self.assertFalse(p.host_url)
                with patch.object(p, "begin") as begin:
                    p.go.click()
                    self.assertEqual(begin.call_args.args[0][0][1], "rtsp://192.168.3.8:554/onvif1")
                    p.finish("")
                p.mode.setCurrentIndex(0)
                p.checked(p.check_id - 1,"192.168.3.4",("timeout",{80:"",5000:"onvif"}))
                self.assertFalse(p.host_url)
                p.checked(p.check_id,"192.168.3.8",("timeout",{80:"",5000:"onvif"}))
                self.assertEqual(p.host_url,"http://192.168.3.8:5000/onvif/device_service")
                p.yoosee.click()
                self.assertEqual(p.mode.currentIndex(), 5)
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

    def wait_for(self, panel, ready):
        end = time.monotonic()+3
        while not ready() and time.monotonic() < end:
            panel.poll()
            time.sleep(.01)
        self.assertTrue(ready())

    def test_router_http_only(self):
        with patch("http.client.HTTPSConnection") as tls, patch("http.client.HTTPConnection") as plain:
            tls.return_value.request.side_effect = ConnectionRefusedError()
            status = plain.return_value.getresponse.return_value.__enter__.return_value
            status.status = 200
            self.assertEqual(devices.router_page("192.168.3.1"), "http://192.168.3.1/")
            plain.return_value.request.side_effect = TimeoutError()
            self.assertEqual(devices.router_page("192.168.3.1"), "")

    def test_rtsp_without_auth(self):
        with patch.object(devices.socket, "create_connection") as sock:
            client = sock.return_value.__enter__.return_value
            client.recv.side_effect = [b"RTSP/", b"1.0 401 Unauthorized\r\n", b"HTTP/1.1 200 OK\r\n"]
            self.assertEqual(devices.rtsp_status("192.168.3.5"), "auth")
            client.sendall.assert_called_once_with(b"OPTIONS * RTSP/1.0\r\nCSeq: 1\r\n\r\n")
            self.assertEqual(devices.rtsp_status("192.168.3.5"), "other")
        with patch.object(devices.socket,"create_connection",side_effect=ConnectionRefusedError):
            self.assertEqual(devices.rtsp_status("192.168.3.5"), "refused")

    def test_check_onvif(self):
        def call(camera, service, method, body, diagnostic):
            self.assertFalse(camera.pw or camera.user)
            self.assertTrue(diagnostic)
            if ":5000/" in camera.url:
                return devices.ET.fromstring("<Body><GetCapabilitiesResponse/></Body>")
            raise PermissionError
        with patch.object(devices.Camera, "call", call), patch.object(devices, "rtsp_status", return_value="timeout"):
            self.assertEqual(devices.camera_check("192.168.3.5"), ("timeout", {80:"auth",5000:"onvif"}))
