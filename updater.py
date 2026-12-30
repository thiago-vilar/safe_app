"""Updates from the official repository over HTTPS, without sending camera data."""
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import requests
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


class Suspended(Exception):
    pass


def describe(error):
    if isinstance(error, Suspended):
        return "Atualizações do Windows suspensas por alerta de segurança. Não execute o atualizador externo."
    if isinstance(error, requests.RequestException):
        return "Sem conexão segura com o servidor de atualizações. Tente novamente mais tarde."
    if isinstance(error, PermissionError):
        return "O Windows negou acesso à pasta. Confira o Histórico de Proteção antes de tentar novamente."
    if isinstance(error, OSError):
        return "Falha ao acessar arquivos. Confira o espaço livre e as cópias de segurança."
    return "Não foi possível validar a atualização. Instalação bloqueada."


VERSION = "0.4.1"
BASE = "https://raw.githubusercontent.com/thiago-vilar/safe_app/main/"
FILES = ("devices.py", "storage.py", "video.py", "mobile.py", "SafeApp.ico", "updater.py", "main.py")


def fetch(path):
    with requests.get(BASE + path, timeout=(6, 12), stream=True, allow_redirects=False) as reply:
        if reply.status_code != 200:
            raise requests.HTTPError("release unavailable")
        data = bytearray()
        for chunk in reply.iter_content(32768):
            data.extend(chunk)
            if len(data) > 1024 * 1024:
                raise ValueError("size")
        return bytes(data)


def version(s):
    if not re.fullmatch(r"[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}", s):
        raise ValueError("version")
    return tuple(map(int, s.split(".")))


def update(root):
    manifest = json.loads(fetch("instalar/versao.json"))
    if manifest.get("status") != "released":
        raise Suspended()
    # The trusted public key ships with the reviewed installation, never over the update feed.
    key = root / "release.pub"
    if key.is_symlink() or not key.is_file():
        raise ValueError("missing trust anchor")
    signature = bytes.fromhex(manifest.pop("signature"))
    signed = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
    try:
        Ed25519PublicKey.from_public_bytes(key.read_bytes()).verify(signature, signed)
    except InvalidSignature as exc:
        raise ValueError("invalid signature") from exc
    if version(manifest["version"]) <= version(VERSION):
        return False
    hashes = manifest["sha256"]
    if set(hashes) != set(FILES):
        raise ValueError("incompatible release")
    with tempfile.TemporaryDirectory(dir=root) as stage:
        changed = []
        for name in FILES:
            dest = root / name
            if dest.is_symlink() or not dest.is_file():
                raise ValueError("invalid installation")
            old = dest.read_bytes()
            if hashlib.sha256(old).hexdigest() == hashes[name]:
                continue
            data = fetch(name)
            if hashlib.sha256(data).hexdigest() != hashes[name]:
                raise ValueError("checksum")
            if name.endswith(".py"):
                compile(data, name, "exec")
            if name == "updater.py" and ('VERSION = "' + manifest["version"] + '"').encode() not in data:
                raise ValueError("release mismatch")
            (Path(stage) / name).write_bytes(data)
            changed.append(name)
        if "updater.py" not in changed:
            raise ValueError("version missing")
        backup = Path(tempfile.mkdtemp(prefix="backup-" + VERSION + "-", dir=root))
        applied = []
        try:
            for name in changed:
                (backup / name).write_bytes((root / name).read_bytes())
                os.replace(Path(stage) / name, root / name)
                applied.append(name)
        except Exception:
            for name in reversed(applied):
                os.replace(backup / name, root / name)
            raise
    return True
