import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import updater
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


class UpdateTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.release = {name: b"# new" for name in updater.FILES}
        self.release["updater.py"] = b'VERSION = "0.5.0"'
        for name in updater.FILES:
            (self.root / name).write_bytes(b"# old")
        self.signer = Ed25519PrivateKey.generate()
        (self.root / "release.pub").write_bytes(self.signer.public_key().public_bytes_raw())
        self.manifest = dict(status="released", version="0.5.0", sha256={
            name: hashlib.sha256(data).hexdigest() for name, data in self.release.items()
        })

    def run_update(self):
        data = json.dumps(self.manifest, sort_keys=True, separators=(",", ":")).encode()
        self.manifest["signature"] = self.signer.sign(data).hex()
        def fetch(path):
            if path == "instalar/versao.json":
                return json.dumps(self.manifest).encode()
            return self.release[path]
        with patch.object(updater, "fetch", fetch):
            return updater.update(self.root)

    def test_current(self):
        self.manifest["version"] = updater.VERSION
        self.assertFalse(self.run_update())

    def test_apply(self):
        self.assertTrue(self.run_update())
        for name, data in self.release.items():
            self.assertEqual((self.root / name).read_bytes(), data)

    def test_checksum(self):
        self.release["main.py"] = b"# wrong"
        with self.assertRaises(ValueError):
            self.run_update()
        self.assertEqual((self.root / "devices.py").read_bytes(), b"# old")

    def test_rollback(self):
        replace = os.replace
        def blocked(src, dst):
            if dst.name == "main.py":
                raise PermissionError()
            replace(src, dst)
        with patch.object(os, "replace", blocked), self.assertRaises(PermissionError):
            self.run_update()
        for name in updater.FILES:
            self.assertEqual((self.root / name).read_bytes(), b"# old")

    def test_forged(self):
        self.signer = Ed25519PrivateKey.generate()
        with self.assertRaisesRegex(ValueError, "signature"):
            self.run_update()
        self.assertEqual((self.root / "main.py").read_bytes(), b"# old")

    def test_suspended(self):
        with patch.object(updater, "fetch", return_value=b'{"status":"suspended"}') as fetch:
            with self.assertRaises(updater.Suspended):
                updater.update(self.root)
            fetch.assert_called_once_with("instalar/versao.json")

    def test_button(self):
        import main
        import time
        app = main.QApplication.instance() or main.QApplication([])
        with (patch.object(main, "updater", updater), patch.object(main, "VIDEOS", self.root),
              patch.object(main, "load", return_value=[]),
              patch.object(main.Connect, "scan"),
              patch.object(updater, "fetch", return_value=b'{"status":"suspended"}') as fetch):
            window = main.Home()
            window.show()
            window.update_btn.click()
            window.update_btn.click()
            until = time.monotonic() + 3
            while window.updating and time.monotonic() < until:
                app.processEvents()
                time.sleep(.01)
            self.assertTrue(window.update_status.isVisible())
            self.assertIn("suspensas", window.update_status.text())
            self.assertTrue(window.update_btn.isEnabled())
            self.assertFalse(window.restart)
            fetch.assert_called_once_with("instalar/versao.json")
            window.close()
