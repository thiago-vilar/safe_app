import base64
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from windows import publish_msi as pub


class Publication(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / pub.NAME
        self.path.write_bytes(b"test")
        self.events = []
        self.feed = {"status": "released", "channel": "stable", "available": False, "msi_version": "0.0.0"}
        self.releases = []

    def gh(self, *args, payload=None):
        if args[:2] == ("release", "list"):
            return json.dumps(self.releases)
        if args[:2] == ("release", "create"):
            self.events.append("release")
            return ""
        if payload:
            self.assertEqual(payload["sha"], "previous")
            self.feed = json.loads(base64.b64decode(payload["content"]))
            self.events.append("feed")
        return json.dumps({"sha": "previous", "content": base64.b64encode(json.dumps(self.feed).encode()).decode()})

    def download(self, url, dest, size, digest, progress):
        self.assertTrue(url.endswith("/" + pub.TAG + "/" + pub.NAME))
        self.events.append("download")
        dest.write_bytes(self.path.read_bytes())

    def run_publish(self, verify, download):
        with patch.object(pub.managed, "verify_msi", side_effect=verify), patch.object(pub, "gh", self.gh), patch.object(pub.managed, "download", side_effect=download):
            pub.publish(self.path, pub.manifest(self.path))

    def test_success(self):
        self.run_publish([None,None], self.download)
        self.assertEqual(self.events, ["release","download","feed"])
        self.assertEqual(self.feed["msi_version"], pub.managed.VERSION)
        self.assertIs(self.feed["available"], True)
        self.assertEqual(self.feed["channel"], "stable")

    def test_pause_prevents_publication(self):
        self.feed["status"] = "suspended"
        with self.assertRaisesRegex(ValueError, "suspenso"):
            self.run_publish([None], self.download)
        self.assertEqual(self.events, [])

    def test_no_signature(self):
        with self.assertRaises(ValueError):
            self.run_publish([ValueError("signature")], self.download)
        self.assertEqual(self.events, [])

    def test_bad_public_copy(self):
        with self.assertRaises(ValueError):
            self.run_publish([None, ValueError("signature")], self.download)
        self.assertNotIn("feed", self.events)

    def test_no_downgrade(self):
        self.feed = {"status":"released", "msi_version":"99.0.0"}
        with self.assertRaises(ValueError):
            self.run_publish([None], self.download)
        self.assertEqual(self.events, [])

    def test_resume(self):
        self.releases = [{"tagName":pub.TAG,"isDraft":False,"isPrerelease":False}]
        self.run_publish([None,None], self.download)
        self.assertEqual(self.events, ["download","feed"])
