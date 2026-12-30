import hashlib, os, ssl, socket, struct, time, unittest, json
from pathlib import Path
from video import Feed
from mobile import Viewer, lan
from storage import open_vault, vault_key
from cryptography.fernet import Fernet, InvalidToken


class MobileTests(unittest.TestCase):
    def test_private(self):
        self.assertFalse(lan("8.8.8.8"))
        self.assertTrue(lan("192.168.0.1"))

    def test_vault(self):
        salt = os.urandom(16)
        blob = (
            b"SAFE1"
            + salt
            + Fernet(vault_key("test", salt)).encrypt(json.dumps(["example"]).encode())
        )
        self.assertEqual(open_vault(blob, "test"), ["example"])
        with self.assertRaises(InvalidToken):
            open_vault(blob, "bad")

    def test_approval(self):
        f = Feed({}, Path("."))
        f.active = True
        v = Viewer("127.0.0.1", [("Jardim", f)], 0)
        addr = v.server.getsockname()
        v.start()

        def read(s, n):
            data = b""
            while len(data) < n:
                b = s.recv(n - len(data))
                if not b:
                    raise EOFError
                data += b
            return data

        def block(s):
            return read(s, struct.unpack("!I", read(s, 4))[0])

        try:
            with socket.create_connection(addr, timeout=4) as raw:
                cert = block(raw)
                ctx = ssl.create_default_context(cadata=ssl.DER_cert_to_PEM_cert(cert))
                with ctx.wrap_socket(raw, server_hostname=addr[0]) as sock:
                    nonce = os.urandom(32)
                    sock.sendall(nonce)
                    for _ in range(50):
                        if v.code:
                            break
                        time.sleep(0.02)
                    self.assertEqual(
                        v.code, hashlib.sha256(cert + nonce).hexdigest()[:12].upper()
                    )
                    self.assertFalse(f.mobile_enabled.is_set())
                    sock.settimeout(0.2)
                    with self.assertRaises(TimeoutError):
                        sock.recv(1)
                    sock.settimeout(3)
                    v.approved.set()
                    self.assertEqual(read(sock, 4), struct.pack("!I", 1))
                    self.assertEqual(block(sock), b"Jardim")
                    self.assertEqual(block(sock), b"")
                    self.assertTrue(f.mobile_enabled.is_set())
        finally:
            v.close()
            v.join(3)
        self.assertFalse(f.mobile_enabled.is_set())
