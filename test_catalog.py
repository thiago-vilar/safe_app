import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import main, catalog, storage


class CatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = main.QApplication.instance() or main.QApplication([])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for obj, attr, val in [(storage, "WINDOWS", False), (storage, "_session", []),
                               (main, "VIDEOS", self.root), (storage, "ROOT", self.root)]:
            p = patch.object(obj, attr, val)
            p.start()
            self.addCleanup(p.stop)
        self.account = dict(label="Entrada", user="local", pw="test-only-01")

    def test_legacy_and_multiple_entries(self):
        storage.remember(["legacy", self.account])
        data = storage.remembered()
        self.assertEqual(data[0], dict(user="", pw="legacy", label=""))
        self.assertEqual(data[1], self.account)
        data[1]["pw"] = "changed"
        self.assertEqual(storage.remembered()[1], self.account)
        self.assertFalse(any(self.root.iterdir()))

    def test_save_failure_leaves_file_intact(self):
        path = self.root / "vault.dat"
        path.write_bytes(b"previous")
        with patch.object(storage, "WINDOWS", True), patch.object(storage, "protect", side_effect=OSError):
            with self.assertRaises(OSError):
                storage.remember([self.account])
            self.assertEqual(path.read_bytes(), b"previous")

    def test_catalog_ui(self):
        dialog = catalog.Catalog(None, True)
        self.addCleanup(dialog.close)
        self.assertFalse(dialog.use.isEnabled())
        def save(entry):
            entry.secret.setText("only-field")
            entry.save()
            return entry.result()
        with patch.object(catalog.Entry, "exec", save):
            dialog.edit()
        self.assertEqual(storage.remembered()[0], dict(label="", user="", pw="only-field"))
        def modify(entry):
            entry.alias.setText("Local")
            entry.account.setText("tester")
            self.assertTrue(entry.secret.text() == "")
            entry.save()
            return entry.result()
        with patch.object(catalog.Entry,"exec",modify):
            dialog.edit(True)
        self.assertEqual(storage.remembered()[0]["pw"], "only-field")
        self.assertNotIn("only-field", dialog.list.item(0).text())
        with patch.object(catalog.QMessageBox,"question",return_value=catalog.QMessageBox.Yes):
            dialog.remove()
        self.assertFalse(storage.remembered())
        self.assertFalse(dialog.use.isEnabled())

    def test_minimal_input_and_reuse(self):
        with patch.object(main, "load", return_value=[]), patch.object(main.Connect,"scan"):
            window = main.Home()
            self.addCleanup(window.close)
            panel = window.empty
            self.assertIn("SafeCam", window.windowTitle())
            self.assertTrue(panel.pw.isHidden())
            self.assertTrue(panel.name.isHidden())
            self.assertTrue(panel.user.isHidden())
            panel.yoosee.click()
            panel.address.setText("192.168.3.4")
            self.assertFalse(panel.pw.isHidden())
            self.assertTrue(panel.user.isHidden())
            self.assertTrue(panel.name.isHidden())
            with patch.object(main, "open_catalog", return_value=self.account), patch.object(panel,"begin") as begin:
                panel.vault.click()
                begin.assert_not_called()
                panel.go.click()
                self.assertEqual(panel.config["user"], self.account["user"])
                self.assertEqual(panel.config["pw"], self.account["pw"])
                self.assertTrue(panel.config["name"])
                begin.assert_called_once()
                panel.finish("")
            panel.edited()
            self.assertFalse(panel.pw.text() or panel.user.text())
            panel.more.click()
            self.assertFalse(panel.name.isHidden())
            panel.more.click()
            self.assertTrue(panel.name.isHidden())
            panel.pw.setText("sample")
            self.assertFalse(panel.user.isHidden())

    @unittest.skipUnless(os.name=="nt", "Windows")
    def test_dpapi_round_trip(self):
        with patch.object(storage, "WINDOWS", True):
            storage.remember([self.account])
            self.assertNotIn(self.account["pw"].encode(), (self.root / "vault.dat").read_bytes())
            self.assertEqual(storage.remembered(), [self.account])
