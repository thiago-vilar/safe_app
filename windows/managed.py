"""Windows Installer owns the machine-wide files. No self-modification."""
import requests

VERSION = "0.5.1"
FEED = "https://raw.githubusercontent.com/thiago-vilar/safe_app/main/instalar/versao.json"


def update(root):
    with requests.get(FEED, timeout=(5, 10), allow_redirects=False) as reply:
        if reply.status_code != 200 or len(reply.content) > 8192:
            raise ValueError()
        info = reply.json()
    if info.get("status") != "released":
        return "Distribuição Windows suspensa. Não execute atualizadores externos."
    if info.get("msi_version") == VERSION:
        return False
    return "Consulte as versões do Safe App no GitHub. A instalação em Program Files é gerenciada pelo Windows Installer."


def describe(error):
    return "Não foi possível consultar atualizações. Confira a conexão e tente novamente."
