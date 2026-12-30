"""One local, manually approved, read-only mobile viewer."""

import hashlib, ipaddress, struct, ssl, socket, threading, tempfile
from datetime import datetime, timezone, timedelta
from pathlib import Path
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

PORT = 48765


def lan(ip):
    return any(
        ipaddress.ip_address(ip) in ipaddress.ip_network(net)
        for net in ("192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12")
    )


def certificate(ip):
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "Safe App")])
    now = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=2))
        .add_extension(
            x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(ip))]),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "session.pem"
        path.write_bytes(
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
            + cert.public_bytes(serialization.Encoding.PEM)
        )
        ctx.load_cert_chain(str(path))
    return ctx, cert.public_bytes(serialization.Encoding.DER)


def block(raw):
    return struct.pack("!I", len(raw)) + raw


class Viewer(threading.Thread):
    def __init__(self, ip, feeds, port=PORT):
        super().__init__(daemon=True)
        if not lan(ip) and ip != "127.0.0.1":
            raise ValueError
        self.feeds = feeds
        self.ctx, self.der = certificate(ip)
        self.server = socket.socket()
        self.server.bind((ip, port))
        self.server.listen(1)
        self.server.settimeout(0.4)
        self.cancel = threading.Event()
        self.approved = threading.Event()
        self.code = ""
        self.status = "Aguardando o celular…"
        self.conn = None

    def close(self):
        self.cancel.set()
        self.server.close()
        if self.conn:
            try:
                self.conn.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def run(self):
        try:
            while not self.cancel.is_set():
                try:
                    client, (ip, _) = self.server.accept()
                    break
                except TimeoutError:
                    continue
            else:
                return
            self.server.close()
            with client:
                if not lan(ip) and ip != "127.0.0.1":
                    return
                client.settimeout(8)
                client.sendall(block(self.der))
                with self.ctx.wrap_socket(client, server_side=True) as s:
                    self.conn = s
                    nonce = b""
                    while len(nonce) < 32:
                        buf = s.recv(32 - len(nonce))
                        if not buf:
                            return
                        nonce += buf
                    self.status = (
                        f"Pedido de {ip}. Compare os códigos antes de autorizar."
                    )
                    self.code = (
                        hashlib.sha256(self.der + nonce).hexdigest()[:12].upper()
                    )
                    for _ in range(450):
                        if self.cancel.wait(0.2):
                            return
                        if self.approved.is_set():
                            break
                    else:
                        return
                    self.status = "Transmitindo o mosaico ao celular"
                    for _, f in self.feeds:
                        f.mobile_enabled.set()
                    while not self.cancel.is_set():
                        s.sendall(struct.pack("!I", len(self.feeds)))
                        for name, f in self.feeds:
                            s.sendall(
                                block(name.encode()[:512])
                                + block((f.mobile_jpeg or b"") if f.active else b"")
                            )
                        self.cancel.wait(0.2)
        except OSError:
            pass
        finally:
            self.server.close()
            for _, f in self.feeds:
                f.mobile_enabled.clear()
                f.mobile_jpeg = None
            self.status = "Sessão encerrada"
