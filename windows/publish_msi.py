"""Publisher tool for maintainers only. Never packaged with the desktop app."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

if __package__:
    from . import managed
else:
    import managed

REPO = "thiago-vilar/safe_app"
FEED = "instalar/versao.json"
TAG = "v" + managed.VERSION
NAME = f"SafeCam-{managed.VERSION}-x64.msi"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def gh(*args, payload=None):
    result = subprocess.run(
        ["gh", *args], input=json.dumps(payload) if payload else None,
        check=True, capture_output=True, text=True, encoding="utf-8",
    )
    return result.stdout.strip()


def sign(path, thumbprint):
    if not re.fullmatch("[a-fA-F0-9]{40}", thumbprint):
        raise ValueError("Identificador do certificado inválido")
    subprocess.run(["signtool.exe", "sign", "/sha1", thumbprint, "/fd", "SHA256",
                    "/tr", "http://timestamp.digicert.com", "/td", "SHA256",
                    str(path)], check=True)


def manifest(path):
    if path.name != NAME or not 0 < path.stat().st_size <= managed.MAX_BYTES:
        raise ValueError("Pacote inesperado")
    managed.verify_msi(path, managed.VERSION)
    return dict(status="released", channel="stable", available=True, msi_version=managed.VERSION,
                msi_size=path.stat().st_size, msi_sha256=digest(path))


def publish(path, metadata):
    api = f"repos/{REPO}/contents/{FEED}"
    ref = json.loads(gh("api", api + "?ref=main"))
    current = json.loads(base64.b64decode(ref["content"]))
    if (current.get("status") != "released" or current.get("channel", "stable") != "stable"):
        raise ValueError("Canal suspenso ou desconhecido. Publicação cancelada.")
    if current.get("msi_version") and managed.version(current["msi_version"]) >= managed.version(managed.VERSION):
        if current == metadata:
            return "Versão já publicada."
        raise ValueError("Versão igual ou superior no canal. Publicação cancelada.")
    releases = json.loads(gh("release", "list", "--repo", REPO, "--json", "tagName,isDraft,isPrerelease", "--limit", "100"))
    existing = next((x for x in releases if x["tagName"] == TAG), None)
    if existing and (existing["isDraft"] or existing["isPrerelease"]):
        raise ValueError("A versão está em rascunho ou pré-lançamento. Revise antes de liberar.")
    if not existing:
        gh("release", "create", TAG, str(path), "--repo", REPO,
           "--target", "main", "--title", "SafeCam " + managed.VERSION,
           "--notes", "Instalação para Windows x64 pelo Windows Installer.")
    # Validate the public artifact through the SafeCam client's download path.
    with tempfile.TemporaryDirectory() as directory:
        downloaded = Path(directory) / NAME
        managed.download(f"{managed.RELEASES}/{TAG}/{NAME}", downloaded,
                         metadata["msi_size"], metadata["msi_sha256"], lambda _: None)
        if manifest(downloaded) != metadata:
            raise ValueError("Pacote publicado diferente do aprovado")
    content = (json.dumps(metadata, indent=2) + "\n").encode()
    gh("api", "--method", "PUT", api, "--input", "-", payload={
        "message": "Liberar atualização Windows " + TAG, "branch": "main",
        "sha": ref["sha"], "content": base64.b64encode(content).decode(),
    })
    after = json.loads(gh("api", api + "?ref=main"))
    if json.loads(base64.b64decode(after["content"])) != metadata:
        raise ValueError("Não foi possível confirmar o canal.")
    return "Canal atualizado para " + TAG


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("msi", type=Path)
    parser.add_argument("--certificate", help="Identificador público do certificado no Windows")
    parser.add_argument("--publish", action="store_true")
    parser.add_argument("--approved-sha256", help="Hash do MSI assinado e aprovado nos testes de Windows")
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.error("A publicação exige a verificação de assinatura no Windows.")
    if args.msi.name != NAME:
        parser.error("Esperado " + NAME)
    path = args.msi.resolve(strict=True)
    if args.certificate:
        if args.publish:
            parser.error("Primeiro assine e valide o pacote em Windows.")
        folder = path.parent / "signed"
        folder.mkdir(exist_ok=True)
        dest = folder / NAME
        with path.open("rb") as source, dest.open("xb") as target:
            shutil.copyfileobj(source, target)
        sign(dest, args.certificate)
        path = dest
    metadata = manifest(path)
    print(json.dumps(metadata, indent=2))
    if args.publish:
        if args.approved_sha256 != metadata["msi_sha256"]:
            parser.error("Informe o SHA-256 do MSI assinado após validar a instalação.")
        print(publish(path, metadata))


if __name__ == "__main__":
    main()
