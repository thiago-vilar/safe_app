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
