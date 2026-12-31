"""Authenticated local V380 H.264 client. Wire layout adapted from
https://github.com/prsyahmi/v380 (MIT, Copyright 2019 Syahmi Azhar).
No cloud login, default passwords, remote controls or firmware changes.
"""
import ipaddress
import secrets
import socket
import string
import struct
import time

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes


class CameraError(Exception):
    pass


def private(ip):
    host = ipaddress.IPv4Address(ip)
    return any(host in ipaddress.ip_network(n) for n in
               ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))


def check_id(value):
    return (isinstance(value, str) and 1 <= len(value) <= 10 and
            value.isascii() and value.isdecimal() and 0 < int(value) <= 0xffffffff)


def announcement(data, sender, networks):
    fields = data.rstrip(b"\x00\r\n").split(b"^")
    if len(fields) < 13 or fields[0] != b"NVDEVRESULT" or fields[3] != sender.encode():
        return None
    ident = fields[12].decode("ascii", "replace").strip()
    address = ipaddress.IPv4Address(sender)
    if check_id(ident) and private(sender) and any(address in n for n in networks):
        return sender, ident


def discover(networks, emit):
    # The vendor discovery message contains no credentials. No host or port sweep.
    if not networks:
        return
    seen = set()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.bind(("", 10009))
        sock.settimeout(.18)
        for _ in range(2):
            sock.sendto(b"NVDEVSEARCH^100", ("255.255.255.255", 10008))
            until = time.monotonic() + .45
            while time.monotonic() < until and len(seen) < 64:
                try:
                    data, (ip, _) = sock.recvfrom(2048)
                except socket.timeout:
                    continue
                info = announcement(data, ip, networks)
                if info and ip not in seen:
                    seen.add(ip)
                    emit(*info)


def login_packet(device_id, user, password):
    name, secret = user.encode(), password.encode()
    if not check_id(device_id) or not 0 < len(name) <= 31 or not 0 < len(secret) <= 15:
        raise CameraError("V380 • informe ID numérico, usuário e senha local de até 15 bytes. Para outra versão use a janela oficial.")
    # Legacy vendor login format. Use only on a trusted LAN with a device-only password.
    nonce = "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(16)).encode()
    block = secret.ljust(16, b"\0")
    for key in (b"macrovideo+*#!^@", nonce):
        enc = Cipher(algorithms.AES(key), modes.ECB()).encryptor()
        block = enc.update(block) + enc.finalize()
    return struct.pack("<IIBII32x32s32s", 1167, 1022, 2, 1, int(device_id),
                       name, nonce + block).ljust(256, b"\0")


def exact(sock, length):
    data = bytearray()
    while len(data) < length:
        part = sock.recv(length - len(data))
        if not part:
            raise CameraError("V380 • câmera encerrou a conexão.")
        data.extend(part)
    return bytes(data)


def frames(ip, ident, user, password, low, stop):
    if not private(ip):
        raise CameraError("V380 • IP fora da rede privada.")
    auth = login_packet(ident, user, password)
    with socket.create_connection((ip, 8800), timeout=5) as conn:
        conn.sendall(auth)
        command, result, ticket = struct.unpack("<II5xI", exact(conn, 17))
        if command != 1168:
            raise CameraError("V380 • resposta de login incompatível.")
        if result == 1018:
            raise CameraError("V380 • confira o ID da câmera.")
        if result != 1001 or not ticket:
            raise CameraError("V380 • acesso recusado. Confira a conta local da câmera.")
    if stop.is_set():
        return
    with socket.create_connection((ip, 8800), timeout=5) as video:
        video.sendall(struct.pack("<IIIHIIII", 301, int(ident), 0, 20, ticket,
                                  0, 4097, int(not low)).ljust(256, b"\0"))
        # Different firmware versions return a variable length stream header.
        reply = bytearray(exact(video, 18))
        command, status = struct.unpack_from("<Ii", reply)
        if command != 401 or status not in (402, 1001):
            raise CameraError("V380 • este firmware não autorizou o vídeo local.")
        video.settimeout(.18)
        deadline = time.monotonic() + .6
        while len(reply) < 412 and time.monotonic() < deadline:
            try:
                extra = video.recv(412 - len(reply))
            except socket.timeout:
                break
            if not extra:
                raise CameraError("V380 • vídeo indisponível.")
            reply.extend(extra)
        video.settimeout(5)
        video.sendall(struct.pack("<Ii", 303, status).ljust(256, b"\0"))
        buf = bytearray()
        expected = total = 0
        while not stop.is_set():
            mark, kind, count, index, size = struct.unpack("<BBxHHH3x", exact(video, 12))
            if mark != 127 or size > 500 or not 0 <= index < count <= 16384:
                raise CameraError("V380 • formato de vídeo incompatível. Use a janela oficial.")
            data = exact(video, size)
            if kind not in (0, 1):
                continue
            if index == 0:
                expected, total = 0, count
                buf.clear()
            if expected != index or total != count:
                raise CameraError("V380 • sequência de vídeo incompleta.")
            buf.extend(data)
            expected += 1
            if expected == total:
                yield bytes(buf)
