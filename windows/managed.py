"""Fetch only published Safe App MSI releases. Windows handles trust, elevation and installation."""
import ctypes as c
import hashlib
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit
from uuid import UUID
import requests

VERSION = "0.6.1"
FEED = "https://raw.githubusercontent.com/thiago-vilar/safe_app/main/instalar/versao.json"
RELEASES = "https://github.com/thiago-vilar/safe_app/releases/download"
FAMILY = "{DAFD11C6-847B-4CEA-93BD-E0B02280D73F}"
MAX_BYTES = 300 * 1024 * 1024


def version(text):
    if not isinstance(text, str) or not re.fullmatch(r"(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){2}", text):
        raise ValueError("version")
    return tuple(map(int, text.split(".")))


def verify_msi(path, expected):
    if sys.platform != "win32":
        raise ValueError("Windows required")
    d, p = c.c_uint32, c.c_void_p

    class FileInfo(c.Structure):
        _fields_ = [("size", d), ("name", c.c_wchar_p), ("handle", p), ("subject", p)]

    class Trust(c.Structure):
        _fields_ = [("size", d), ("policy", p), ("sip", p), ("ui", d),
                    ("revocation", d), ("choice", d), ("file", c.POINTER(FileInfo)),
                    ("action", d), ("state", p), ("url", p), ("flags", d),
                    ("context", d), ("settings", p)]

    file_info = FileInfo(c.sizeof(FileInfo), str(path), None, None)
    trust = Trust(c.sizeof(Trust), None, None, 2, 1, 1, c.pointer(file_info))
    action = c.create_string_buffer(UUID("00aac56b-cd44-11d0-8cc2-00c04fc295ee").bytes_le)
    check = c.WinDLL("wintrust.dll").WinVerifyTrust
    check.argtypes = [p, p, c.POINTER(Trust)]
    check.restype = c.c_long
    if check(None, action, c.byref(trust)) != 0:
        raise ValueError("signature")

    msi = c.WinDLL("msi.dll")
    db = d()
    if msi.MsiOpenDatabaseW(str(path), None, c.byref(db)):
        raise ValueError("database")
    try:
        for key, value in (("ProductName", "Safe App"), ("UpgradeCode", FAMILY), ("ProductVersion", expected)):
            view, record = d(), d()
            sql = f"SELECT `Value` FROM `Property` WHERE `Property`='{key}'"
            if msi.MsiDatabaseOpenViewW(db, sql, c.byref(view)):
                raise ValueError("view")
            try:
                if msi.MsiViewExecute(view, 0) or msi.MsiViewFetch(view, c.byref(record)):
                    raise ValueError("property")
                buf, size = c.create_unicode_buffer(256), d(256)
                if msi.MsiRecordGetStringW(record, 1, buf, c.byref(size)) or buf.value != value:
                    raise ValueError("identity")
            finally:
                if record.value:
                    msi.MsiCloseHandle(record)
                msi.MsiCloseHandle(view)
    finally:
        msi.MsiCloseHandle(db)


def download(url, path, size, digest, progress):
    start = time.monotonic()
    for attempt in range(2):
        with requests.get(url, timeout=(6, 20), allow_redirects=False, stream=True) as response:
            if response.is_redirect and not attempt:
                url = response.headers["Location"]
                dest = urlsplit(url)
                if dest.scheme != "https" or dest.netloc != "release-assets.githubusercontent.com":
                    raise ValueError("redirect")
                continue
            if response.status_code != 200:
                raise requests.HTTPError()
            written, sha = 0, hashlib.sha256()
            with path.open("xb") as output:
                for block in response.iter_content(262144):
                    written += len(block)
                    if written > size or time.monotonic() - start > 600:
                        raise ValueError("length")
                    sha.update(block)
                    output.write(block)
                    progress(f"Baixando atualização • {written * 100 // size}%")
            if written != size or sha.hexdigest() != digest:
                raise ValueError("checksum")
            return
    raise ValueError("redirect")


class Installer:
    def __init__(self, folder, path, target, digest):
        self.folder, self.path, self.target, self.digest = folder, path, target, digest

    def launch(self):
        # Start only after the UI is ready to close. Preserve all Windows prompts.
        with self.path.open("rb") as file:
            if hashlib.file_digest(file, "sha256").hexdigest() != self.digest:
                raise ValueError("changed")
        verify_msi(self.path, self.target)
        system = c.create_unicode_buffer(32768)
        if not 0 < c.WinDLL("kernel32.dll").GetSystemDirectoryW(system, len(system)) < len(system):
            raise OSError()
        subprocess.Popen([str(Path(system.value) / "msiexec.exe"), "/i", str(self.path)],
                         cwd=system.value)


def update(root, progress=lambda message: None):
    with requests.get(FEED, timeout=(5, 10), allow_redirects=False, stream=True) as reply:
        if reply.status_code != 200:
            raise requests.HTTPError()
        import json
        raw = reply.raw.read(8193, decode_content=True)
        if len(raw) > 8192:
            raise ValueError("feed")
        info = json.loads(raw)
    if info.get("status") != "released":
        return f"Versão instalada • {VERSION}. Publicação de atualizações pausada por segurança. Nenhuma alteração feita."
    target = info["msi_version"]
    if version(target) <= version(VERSION):
        return False
    size, digest = info["msi_size"], info["msi_sha256"]
    if type(size) is not int or not 0 < size <= MAX_BYTES or not re.fullmatch("[0-9a-f]{64}", digest):
        raise ValueError("metadata")
    name = f"SafeApp-{target}-x64.msi"
    folder = Path(tempfile.mkdtemp(prefix="SafeApp-MSI-"))
    path = folder / name
    try:
        download(f"{RELEASES}/v{target}/{name}", path, size, digest, progress)
        progress("Conferindo assinatura e versão do instalador…")
        verify_msi(path, target)
        return Installer(folder, path, target, digest)
    except Exception:
        path.unlink(missing_ok=True)
        folder.rmdir()
        raise


def describe(error):
    if isinstance(error, requests.RequestException):
        return "Falha de conexão com o GitHub. Tente novamente mais tarde."
    if isinstance(error, OSError):
        return "O Windows não conseguiu preparar a instalação. Confira o espaço livre e o Histórico de Proteção."
    return "Atualização interrompida. Não foi possível validar a versão, a integridade ou a assinatura do pacote."
