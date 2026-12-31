import ctypes as c
import json, os
from pathlib import Path

ROOT = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "SafeApp"
CONFIG = ROOT / "devices.dat"
VIDEOS = ROOT / "Videos"


class Blob(c.Structure):
    _fields_ = [("size", c.c_uint32), ("data", c.c_void_p)]


def protect(raw, encrypt):
    mem = c.create_string_buffer(raw)
    src = Blob(len(raw), c.addressof(mem))
    dst = Blob()
    fn = (
        c.windll.crypt32.CryptProtectData
        if encrypt
        else c.windll.crypt32.CryptUnprotectData
    )
    if not fn(c.byref(src), None, None, None, None, 1, c.byref(dst)):
        raise OSError
    try:
        return c.string_at(dst.data, dst.size)
    finally:
        c.windll.kernel32.LocalFree(c.c_void_p(dst.data))


def save(items):
    if os.name != "nt":
        return
    tmp = CONFIG.with_suffix(".tmp")
    tmp.write_bytes(protect(json.dumps(items).encode(), True))
    tmp.replace(CONFIG)


def load():
    if os.name != "nt" or not CONFIG.exists():
        return []
    return json.loads(protect(CONFIG.read_bytes(), False))


def vault_key(pin, salt):
    import base64
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

    return base64.urlsafe_b64encode(
        Scrypt(salt=salt, length=32, n=2**16, r=8, p=1).derive(pin.encode())
    )


def open_vault(blob, pin):
    from cryptography.fernet import Fernet

    if not blob.startswith(b"SAFE1"):
        raise ValueError
    entries = json.loads(Fernet(vault_key(pin, blob[5:21])).decrypt(blob[21:]))
    if not isinstance(entries, list) or not all(isinstance(v, str) for v in entries):
        raise ValueError
    return entries


WINDOWS = os.name == "nt"
_session = []


def normalize(entries):
    if not isinstance(entries, list):
        raise ValueError("Invalid catalog")
    result = []
    for item in entries:
        if isinstance(item, str):  # Old .safe imports stored only passwords.
            item = dict(label="", user="", pw=item)
        if not isinstance(item, dict) or not all(isinstance(item.get(k), str) for k in ("label", "user", "pw")):
            raise ValueError("Invalid entry")
        result.append({k: item[k] for k in ("label", "user", "pw")})
    return result


def remember(entries):
    entries = normalize(entries)
    if not WINDOWS:
        _session[:] = entries
        return
    from tempfile import NamedTemporaryFile
    encrypted = protect(json.dumps(entries).encode(), True)
    ROOT.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=ROOT, delete=False) as output:
        tmp = Path(output.name)
        try:
            output.write(encrypted)
            output.close()
            tmp.replace(ROOT / "vault.dat")
        finally:
            tmp.unlink(missing_ok=True)


def remembered():
    if not WINDOWS:
        return normalize(_session)
    path = ROOT / "vault.dat"
    if not path.exists():
        return []
    return normalize(json.loads(protect(path.read_bytes(), False)))
