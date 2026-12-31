import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import time
import unittest
from unittest.mock import patch
from windows import managed as m


class ManagedTests(unittest.TestCase):
    def setUp(self):
        major, minor, build = m.version(m.VERSION)
        self.target = f"{major}.{minor}.{build + 1}"
        self.feed = dict(status="released", msi_version=self.target, msi_size=3,
                         msi_sha256=hashlib.sha256(b"msi").hexdigest())
        self.requests = patch.object(m.requests, "get").start()
        self.addCleanup(patch.stopall)
        response = self.requests.return_value.__enter__.return_value
        response.status_code = 200
        response.is_redirect = False
        response.raw.read.side_effect = lambda *a, **kw: json.dumps(self.feed).encode()
        response.iter_content.return_value = [b"msi"]
        self.response = response
        self.trust = patch.object(m, "verify_msi").start()

    def test_empty_active_channel(self):
        self.feed = dict(status="released", channel="stable", available=False, msi_version="0.0.0")
        self.assertIs(m.update(None), False)
        self.assertEqual(self.requests.call_count, 1)
        self.trust.assert_not_called()

    def test_reject_inconsistent_channel(self):
        for change in ({"available":False}, {"available":"false"}, {"msi_version":"0.0.0"},
                       {"channel":"beta"}, {"status":"invalid"}, {"msi_size":-1}):
            with self.subTest(change=change), patch.dict(self.feed, change):
                with self.assertRaises(ValueError):
                    m.update(None)
        self.trust.assert_not_called()

    def test_withdrawn_during_download(self):
        def pause(path, version):
            self.downloaded = path
            self.feed["status"] = "suspended"
        self.trust.side_effect = pause
        with self.assertRaisesRegex(ValueError, "withdrawn"):
            m.update(None)
        self.assertFalse(self.downloaded.parent.exists())

    def test_paused(self):
        self.feed["status"] = "suspended"
        self.assertIn("pausada", m.update(None))
        self.assertEqual(self.requests.call_count, 1)

    def test_older(self):
        for target in ("0.5.1", m.VERSION):
            self.feed["msi_version"] = target
            self.assertIs(m.update(None), False)
        self.assertEqual(self.requests.call_count, 2)

    def test_bad_hash(self):
        self.response.iter_content.return_value = [b"bad"]
        with self.assertRaisesRegex(ValueError, "checksum"):
            m.update(None)
        self.trust.assert_not_called()

    def test_untrusted(self):
        self.trust.side_effect = ValueError("signature")
        with self.assertRaisesRegex(ValueError, "signature"):
            m.update(None)

    def test_redirect(self):
        self.response.is_redirect = True
        self.response.headers = {"Location":"https://example.org/unexpected"}
        with self.assertRaisesRegex(ValueError, "redirect"):
            m.update(None)

    def test_modified_after_check(self):
        result = m.update(None)
        self.addCleanup(shutil.rmtree, result.folder)
        result.path.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "changed"):
            result.launch()

    def test_signature_rechecked_before_windows_installer(self):
        result = m.update(None)
        self.addCleanup(shutil.rmtree, result.folder)
        self.trust.side_effect = ValueError("signature")
        with patch.object(m.subprocess, "Popen") as launch:
            with self.assertRaisesRegex(ValueError, "signature"):
                result.launch()
            launch.assert_not_called()

    def test_ui(self):
        import main
        app = main.QApplication.instance() or main.QApplication([])
        with (tempfile.TemporaryDirectory() as d,
              patch.object(main, "VIDEOS", Path(d)),
              patch.object(main, "load", return_value=[]),
              patch.object(main.Connect, "scan"), patch.object(main, "updater", m),
              patch.object(m.c, "WinDLL", create=True) as dll,
              patch.object(m.subprocess, "Popen") as launch):
            system = Path(d) / "System32"
            def system_directory(buf, capacity):
                buf.value = str(system)
                return len(buf.value)
            dll.return_value.GetSystemDirectoryW.side_effect = system_directory
            w = main.Home()
            w.show()
            self.addCleanup(w.close)
            def click():
                w.update_btn.click()
                self.assertFalse(w.update_btn.isEnabled())
                w.update_btn.click()  # A second click while busy must be ignored.
                until = time.monotonic() + 4
                while w.updating and time.monotonic() < until:
                    app.processEvents()
                    time.sleep(.01)
                self.assertFalse(w.updating)
            with patch.dict(self.feed, dict(status="released", available=False,
                                            channel="stable", msi_version="0.0.0"), clear=True):
                click()
                self.assertIn("Nenhuma atualização", w.update_status.text())
                self.assertTrue(w.isVisible())
                launch.assert_not_called()
            self.requests.reset_mock()
            self.feed["status"] = "suspended"
            click()
            self.assertIn("pausada", w.update_status.text())
            self.assertEqual(self.requests.call_count, 1)
            self.trust.assert_not_called()
            launch.assert_not_called()
            self.feed["status"] = "released"
            self.trust.side_effect = ValueError("signature")
            click()
            self.assertTrue(w.isVisible())
            self.assertIn("assinatura", w.update_status.text())
            launch.assert_not_called()
            self.trust.side_effect = None
            click()
            launch.assert_called_once()
            path, target = self.trust.call_args.args
            self.addCleanup(shutil.rmtree, path.parent)
            self.assertEqual(target, self.target)
            self.assertEqual(path.name, f"SafeCam-{target}-x64.msi")
            self.assertEqual(self.trust.call_count, 3)
            self.assertEqual(self.requests.call_count, 6)
            launch.assert_called_once_with(
                [str(system / "msiexec.exe"), "/i", str(path)], cwd=str(system)
            )
            self.assertFalse(w.isVisible())
