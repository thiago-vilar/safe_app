import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import time
import unittest
from unittest.mock import MagicMock, patch
from windows import managed as m


class ManagedTests(unittest.TestCase):
    def setUp(self):
        self.feed = dict(status="released", msi_version="0.5.3", msi_size=3,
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

    def test_ui(self):
        import main
        app = main.QApplication.instance() or main.QApplication([])
        with (tempfile.TemporaryDirectory() as d,
              patch.object(main, "VIDEOS", Path(d)),
              patch.object(main, "load", return_value=[]),
              patch.object(main.Connect, "scan"), patch.object(main, "updater", m),
              patch.object(m.Installer, "launch", autospec=True) as launch):
            w = main.Home()
            w.show()
            self.addCleanup(w.close)
            def click():
                w.update_btn.click()
                until = time.monotonic() + 4
                while w.updating and time.monotonic() < until:
                    app.processEvents()
                    time.sleep(.01)
                self.assertFalse(w.updating)
            self.trust.side_effect = ValueError("signature")
            click()
            self.assertTrue(w.isVisible())
            self.assertIn("assinatura", w.update_status.text())
            launch.assert_not_called()
            self.trust.side_effect = None
            click()
            launch.assert_called_once()
            self.addCleanup(shutil.rmtree, launch.call_args.args[0].folder)
            self.assertFalse(w.isVisible())
