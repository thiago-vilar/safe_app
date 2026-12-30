import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import updater


class UpdateTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.release = {name: b"# new" for name in updater.FILES}
        self.release["updater.py"] = b'VERSION = "0.5.0"'
        for name in updater.FILES:
            (self.root / name).write_bytes(b"# old")
        self.manifest = dict(version="0.5.0", sha256={
            name: hashlib.sha256(data).hexdigest() for name, data in self.release.items()
        })

    def run_update(self):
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
