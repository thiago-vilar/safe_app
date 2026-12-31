"""Build with Python 3.11+ and wixl 0.106. Only inputs from packages.txt and the allowlist."""
import hashlib
import shutil
import subprocess
import sys
import tempfile
import uuid
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
UPGRADE = uuid.UUID("dafd11c6-847b-4cea-93bd-e0b02280d73f")
VERSION = "0.7.1"
MSI = f"SafeCam-{VERSION}-x64.msi"
node = ET.SubElement


def stage(base, cache):
    dest = base / "payload"
    run = dest / "runtime"
    run.mkdir(parents=True)
    for line in (HERE / "packages.txt").read_text().splitlines():
        size, digest, url = line.split()
        package = cache / url.rsplit("/", 1)[1]
        if not package.exists():
            with urlopen(url, timeout=90) as stream:
                package.write_bytes(stream.read(int(size) + 1))
        if package.stat().st_size != int(size) or hashlib.sha256(package.read_bytes()).hexdigest() != digest:
            raise ValueError(package.name)
        with zipfile.ZipFile(package) as archive:
            for info in archive.infolist():
                path = info.filename
                if package.name.lower().startswith("pyside6_addons") and path not in {
                    "PySide6/QtMultimedia.pyd", "PySide6/Qt6Multimedia.dll",
                    "PySide6/plugins/multimedia/ffmpegmediaplugin.dll",
                    "PySide6/avcodec-61.dll", "PySide6/avformat-61.dll",
                    "PySide6/avutil-59.dll", "PySide6/swresample-5.dll",
                    "PySide6/swscale-8.dll",
                } and ".dist-info/" not in path:
                    continue
                if info.is_dir() or (path.lower().endswith(".exe") and path != "pythonw.exe"):
                    continue
                if ".." in Path(path).parts or Path(path).is_absolute() or "\\" in path:
                    raise ValueError(path)
                if (run / path).exists():
                    raise ValueError("Duplicate " + path)
                archive.extract(info, run)
    (run / "python313._pth").write_bytes(b"python313.zip\r\n.\r\n..\r\n")
    for name in ("devices.py", "main.py", "catalog.py", "video.py", "storage.py", "mobile.py", "SafeCam.ico", "v380.py", "extras.py", "window_input.py", "V380-LICENSE.txt"):
        shutil.copyfile(ROOT / name, dest / name)
    shutil.copyfile(HERE / "managed.py", dest / "updater.py")
    app = dest / "main.py"
    text = app.read_text(encoding="utf8")
    start = text.index("Ctrl+U • Verificar e instalar")
    end = text.index('"', start)
    app.write_text(text[:start] + "Ctrl+U • Buscar atualização assinada. Ao iniciar a instalação, o SafeCam fecha e as gravações no PC param." + text[end:], encoding="utf8")
    return dest


def wix(base, dest):
    wixroot = ET.Element("Wix", xmlns="http://schemas.microsoft.com/wix/2006/wi")
    product = node(wixroot, "Product", Id="*", Name="SafeCam", Version=VERSION, Language="1033",
                   Manufacturer="Thiago Vilar", UpgradeCode=str(UPGRADE).upper())
    node(product, "Package", InstallerVersion="500", Compressed="yes", InstallScope="perMachine")
    node(product, "MajorUpgrade", DowngradeErrorMessage="Uma versão mais recente já está instalada.")
    node(product, "Media", Id="1", Cabinet="safe.cab", EmbedCab="yes")
    node(product, "Icon", Id="SafeCam.exe", SourceFile="payload/SafeCam.ico")
    node(product, "Property", Id="ARPPRODUCTICON", Value="SafeCam.exe")
    target = node(product, "Directory", Id="TARGETDIR", Name="SourceDir")
    for folder in ["DesktopFolder", "ProgramMenuFolder"]:
        node(target, "Directory", Id=folder)
    pf = node(target, "Directory", Id="ProgramFiles64Folder")
    dirs = {dest: node(pf, "Directory", Id="INSTALLDIR", Name="SafeCam")}
    feature = node(product, "Feature", Id="Application", Title="SafeCam", Level="1")
    for p in sorted(dest.rglob("*")):
        name = p.relative_to(dest).as_posix()
        guid = uuid.uuid5(UPGRADE, "safecam/" + name.lower())
        key = guid.hex
        if p.is_dir():
            dirs[p] = node(dirs[p.parent], "Directory", Id="D"+key, Name=p.name)
            continue
        comp = node(dirs[p.parent], "Component", Id="C"+key, Guid=str(guid), Win64="yes")
        node(feature, "ComponentRef", Id=comp.get("Id"))
        file = node(comp, "File", Id="F"+key, Source=p.relative_to(base).as_posix(), KeyPath="yes")
        if name == "runtime/pythonw.exe":
            for folder in ["DesktopFolder", "ProgramMenuFolder"]:
                node(file, "Shortcut", Id="Safe"+folder, Directory=folder, Name="SafeCam",
                     Arguments='-B -X utf8 "[INSTALLDIR]main.py"', WorkingDirectory="INSTALLDIR",
                     Advertise="yes", Icon="SafeCam.exe", IconIndex="0")
    ET.ElementTree(wixroot).write(base / "safe.wxs", encoding="utf-8", xml_declaration=True)


def build(cache, output):
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        dest = stage(base, cache)
        wix(base, dest)
        subprocess.run(["wixl", "-a", "x64", "-o", str(output), "safe.wxs"], cwd=base, check=True)
        subprocess.run(["msiextract", "-C", str(base / "extracted"), str(output)],
                       check=True, stdout=subprocess.DEVNULL)
        extracted, = (base / "extracted").rglob("SafeCam")
        def hashes(folder):
            return {p.relative_to(folder): hashlib.sha256(p.read_bytes()).digest()
                    for p in folder.rglob("*") if p.is_file()}
        if hashes(dest) != hashes(extracted):
            raise ValueError("Payload verification failed")
        print("Verified", len(hashes(dest)), "files")


if __name__ == "__main__":
    build(Path(sys.argv[1]).resolve(), Path(MSI).resolve())
