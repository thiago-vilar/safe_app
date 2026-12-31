import sys, uuid, threading, queue, shutil
from pathlib import Path
import subprocess
if (Path(__file__).resolve().parent / "windows" / "managed.py").exists():
    from windows import managed as updater
else:
    import updater
import v380
import ipaddress
from devices import windows_network, client_addresses, camera_check, router_page
from PySide6.QtGui import QIcon

APP_DIR = Path(__file__).resolve().parent
from PySide6.QtWidgets import QInputDialog
from PySide6.QtNetwork import QNetworkInterface
from catalog import open_catalog
from mobile import Viewer, lan
from urllib.parse import urlsplit
from PySide6.QtWidgets import (
    QApplication,
    QWidget,
    QDialog,
    QLabel,
    QPushButton,
    QLineEdit,
    QComboBox,
    QCheckBox,
    QDateTimeEdit,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QMessageBox,
    QFileDialog,
    QListWidget,
    QSlider,
    QScrollArea,
    QFrame,
    QSizePolicy,
    QStackedWidget,
    QListWidgetItem,
)
from PySide6.QtCore import Qt, QTimer, QDateTime, QUrl, QLockFile
from PySide6.QtGui import QPixmap, QDesktopServices
from devices import Camera, discover, endpoint, nearby, camera_url, local
import time
from video import Feed
from storage import ROOT, VIDEOS, load, save

CSS = """
* {font-family:'Segoe UI','DejaVu Sans';font-size:14px;color:#e7eff7}
QWidget {background:#0b111b}
QLabel {background:transparent}
QLabel#title {font-size:24px;font-weight:700}
QLabel#sub {color:#98acc2;font-size:13px}
QLabel#logo {font-size:22px;font-weight:800;color:#55e4bf;letter-spacing:2px}
QFrame#tile {background:#121e2c;border:1px solid #243449;border-radius:12px}
QLabel#screen {background:#070c13;color:#8199ae;border-radius:6px}
QPushButton,QLineEdit,QComboBox,QDateTimeEdit,QListWidget {border:1px solid #2b4055;border-radius:7px;padding:8px;background:#162437}
QPushButton {font-weight:600;padding:8px 13px}
QPushButton:hover,QPushButton:checked {background:#214d53;color:#80ffdd}
QPushButton#primary {background:#53e6bd;color:#062d28;border:none}
QPushButton#primary:hover {background:#90ffdb}
QPushButton:disabled {color:#74839a}
QListWidget::item {padding:8px}
QListWidget::item:selected {background:#215452;color:#fff}
QCheckBox {background:transparent}
QScrollArea {border:0}
QCheckBox::indicator {border:1px solid #6e91ab;background:#132535;width:16px;height:16px;border-radius:4px} QCheckBox::indicator:checked {background:#53e6bd}
QSlider::groove:horizontal{height:5px;background:#294054}
QSlider::handle:horizontal{width:12px;margin:-5px 0;background:#53e6bd;border-radius:5px}
"""


def label(t, style=""):
    w = QLabel(t)
    w.setObjectName(style)
    w.setTextFormat(Qt.PlainText)
    w.setWordWrap(len(t) > 55)
    return w


def btn(t, fn, main=False):
    b = QPushButton(t)
    b.clicked.connect(lambda: fn())
    if main:
        b.setObjectName("primary")
    return b


def line(hint, txt=""):
    w = QLineEdit(txt)
    w.setPlaceholderText(hint)
    return w


def row(*widgets):
    box = QHBoxLayout()
    for w in widgets:
        if w is None:
            box.addStretch()
        else:
            box.addWidget(w)
    return box


def alert(parent, t):
    QMessageBox.information(parent, "SafeCam", t)


def confirm(parent, t):
    return QMessageBox.question(parent, "SafeCam", t) == QMessageBox.Yes


def show_image(w, im):
    if im is not None:
        w.setPixmap(
            QPixmap.fromImage(im).scaled(
                w.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
        )


def screen():
    w = label("Aguardando vídeo…", "screen")
    w.setAlignment(Qt.AlignCenter)
    w.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
    return w


def tick(parent, fn, ms=100):
    timer = QTimer(parent)
    timer.timeout.connect(fn)
    timer.start(ms)
    return timer


class Player(QDialog):
    def __init__(self, parent, source, start=None, live=None):
        super().__init__(parent)
        self.setWindowTitle(source["name"])
        self.resize(980, 642)
        self.s = source

        self.live = live
        if live:
            live.expanded.set()
        box = QVBoxLayout(self)
        self.pic = screen()
        box.addLayout(
            row(
                label(source["name"], "title"),
                None,
                label(
                    "Arquivo local"
                    if source.get("file")
                    else "Reprodução remota · confira o horário na imagem"
                    if start
                    else "Vídeo ao vivo",
                    "sub",
                ),
            )
        )
        box.addWidget(self.pic, 1)
        self.info = label("", "sub")
        self.info.setWordWrap(True)
        self.info.setMinimumWidth(200)
        self.bar = QSlider(Qt.Horizontal)
        self.bar.sliderReleased.connect(self.seek)
        self.pause = btn("Pausar", self.toggle)
        if source.get("file"):
            box.addWidget(self.bar)
        else:
            self.pause.hide()
        box.addLayout(
            row(
                self.info,
                None,
                self.pause,
                btn("Salvar imagem", self.snap),
                btn("Fechar", self.close),
            )
        )
        self.feed = live or Feed(source, start=start)
        if not live:
            self.feed.start()
        self.timer = tick(self, self.refresh)
        self.finished.connect(self.finish)
        self.finished.connect(self.deleteLater)

    def finish(self, *_):
        self.timer.stop()
        if self.live:
            self.live.expanded.clear()
        if not self.live:
            self.feed.stop.set()

    def seek(self):
        self.feed.stop.set()
        self.feed = Feed(self.s, offset=self.bar.value() / 1000)
        self.feed.start()
        self.pause.setText("Pausar")

    def toggle(self):
        if self.feed.paused.is_set():
            self.feed.paused.clear()
            self.pause.setText("Pausar")
        else:
            self.feed.paused.set()
            self.pause.setText("Continuar")

    def refresh(self):
        f = self.feed
        if f.image is not None and (f.active or self.s.get("file")):
            show_image(self.pic, f.image)
        else:
            self.pic.setText(f.state)
        self.pause.setEnabled(f.is_alive())
        self.info.setText(
            f.state
            + (
                f"   •   {f.position:.1f} / {f.duration:.1f} s"
                if self.s.get("file")
                else ""
            )
        )
        if not self.bar.isSliderDown():
            self.bar.setRange(0, int(f.duration * 1000))
            self.bar.setValue(int(f.position * 1000))

    def snap(self):
        im = self.feed.image
        if im is None or (not self.s.get("file") and not self.feed.active):
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Salvar imagem", "captura.png", "PNG (*.png)"
        )
        if path and not im.save(path, "PNG"):
            alert(self, "Não foi possível salvar.")


class Setup(QDialog):
    def __init__(self, parent, item=None):
        super().__init__(parent)
        self.setWindowTitle("Conexão local")
        self.resize(730, 600)
        self.item = item or {}
        s = self.item
        b = QVBoxLayout(self)
        b.setSpacing(10)
        b.addWidget(label("Câmera ou canal do NVR", "title"))
        b.addWidget(
            label(
                "Use a conta local do aparelho. Confira o IP antes de informar a senha. Para o NVR, adicione cada canal separadamente.",
                "sub",
            )
        )
        self.name = line("Nome · ex. Garagem", s.get("name", ""))
        self.device = QComboBox()
        self.device.setEditable(True)
        self.device.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.device.lineEdit().setPlaceholderText(
            "IP local ou endereço ONVIF com porta"
        )
        self.device.setCurrentText(s.get("device", ""))
        self.user = line("Usuário local", s.get("user", ""))
        self.pw = line("Senha local", s.get("pw", ""))
        self.pw.setEchoMode(QLineEdit.Password)
        self.vault = btn("Usar senha", self.pick_password)
        self.url = line(
            "rtsp://192.168.1.20:554/caminho ou HTTP MJPEG", s.get("url", "")
        )
        self.profiles = QComboBox()
        self.profiles.setSizeAdjustPolicy(
            QComboBox.AdjustToMinimumContentsLengthWithIcon
        )
        self.profiles.activated.connect(self.choose)
        self.record = QCheckBox("Gravar vídeo continuamente neste PC")
        self.record.setChecked(s.get("record", False))
        self.msg = label(
            "Use Buscar na rede ou cole a URL de vídeo diretamente.", "sub"
        )
        self.search = btn("Buscar na rede", lambda: self.task("busca"))
        self.channels = btn("Canais ao vivo", lambda: self.task("canais"))
        b.addWidget(self.name)

        b.addLayout(row(self.user, self.pw, self.vault))
        self.mode = QComboBox()
        self.mode.addItems(
            ["Buscar câmera ou canal ONVIF", "Endereço direto • RTSP ou MJPEG"]
        )
        b.insertWidget(3, self.mode)
        self.lookup = QWidget()
        self.lookup.setLayout(row(self.device, self.search))
        b.insertWidget(4, self.lookup)
        self.probe = QWidget()
        self.probe.setLayout(row(self.channels, self.profiles))
        b.addWidget(self.probe)
        self.mode.currentIndexChanged.connect(self.mode_changed)

        self.msg.setWordWrap(True)
        b.addWidget(self.msg)
        b.addWidget(label("Endereço do vídeo ao vivo"))
        b.addWidget(self.url)
        b.addWidget(self.record)
        b.addWidget(
            label(
                "Para consultar cartão ou SSD, salve o canal e abra Histórico → Consultar cartão / NVR.",
                "sub",
            )
        )
        b.addLayout(
            row(
                None,
                btn("Cancelar", self.reject),
                btn("Testar vídeo", self.test_video),
                btn("Salvar canal", self.submit, True),
            )
        )
        self.results = queue.Queue()
        self.timer = tick(self, self.poll)
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)
        self.device.editTextChanged.connect(self.invalidate)
        self.user.textEdited.connect(self.invalidate)
        self.pw.textEdited.connect(self.invalidate)
        if s.get("url") and not s.get("device"):
            self.mode.setCurrentIndex(1)

    def mode_changed(self, mode):
        self.lookup.setVisible(not mode)
        self.probe.setVisible(not mode)
        self.invalidate()
        self.msg.setText(
            "Cole a URL local fornecida pelo fabricante. Use o IP da câmera, sem senha na URL."
            if mode
            else "Busque o aparelho e selecione Canais ao vivo."
        )

    def pick_password(self):
        entry = open_catalog(self, pick=True)
        if entry:
            self.user.setText(entry["user"])
            self.pw.setText(entry["pw"])
            self.invalidate()
            if hasattr(self, "credentials"):
                self.credentials()

    def invalidate(self, *_):
        self.profiles.clear()

    def addr(self):
        if self.mode.currentIndex() == 1:
            return ""
        d = self.device.currentText().strip()
        if not d:
            return ""
        return endpoint(d if "://" in d else "http://" + d + "/onvif/device_service")

    def task(self, kind):
        try:
            cam = (
                None
                if kind == "busca"
                else Camera(self.addr(), self.user.text(), self.pw.text())
            )
        except Exception:
            return alert(self, "Informe o IPv4 local ou a URL ONVIF correta.")
        if (
            cam is not None
            and self.item.get("device")
            and urlsplit(self.item["device"]).hostname != cam.ip
            and self.pw.text()
            and not confirm(
                self, "O IP mudou. Usar as credenciais neste novo aparelho?"
            )
        ):
            return
        self.invalidate()
        for w in (
            self.search,
            self.channels,
            self.device,
            self.mode,
            self.vault,
            self.user,
            self.pw,
        ):
            w.setEnabled(False)
        self.msg.setText("Consultando a rede local…")

        def work():
            try:
                data = discover() if cam is None else cam.list_sources()
                self.results.put((kind, data, ""))
            except PermissionError:
                self.results.put(
                    (
                        kind,
                        [],
                        "Acesso negado. Confira a conta ONVIF e a hora da câmera.",
                    )
                )
            except Exception:
                self.results.put(
                    (
                        kind,
                        [],
                        "Serviço indisponível. Verifique IP, porta, conta e suporte ONVIF.",
                    )
                )

        threading.Thread(target=work, daemon=True).start()

    def poll(self):
        if self.results.empty():
            return
        kind, items, err = self.results.get()
        for w in (
            self.search,
            self.channels,
            self.device,
            self.mode,
            self.vault,
            self.user,
            self.pw,
        ):
            w.setEnabled(True)
        if not items:
            self.msg.setText(
                err
                or "Nenhum resultado. Tente o endereço manual ou confira se o serviço está ativo."
            )
            return
        if kind == "busca":
            self.device.clear()
            self.device.addItems([""] + items)
            self.device.showPopup()
            self.msg.setText(
                "Selecione o dispositivo e confira o IP antes de consultar os canais."
            )
            return
        for name, url in items:
            self.profiles.addItem(name, url)
        self.choose(0)
        self.msg.setText("Escolha o canal, teste o vídeo e salve.")

    def choose(self, i):
        if i >= 0:
            self.url.setText(self.profiles.itemData(i))

    def test_video(self):
        try:
            url = endpoint(self.url.text())
            self.check_host(url)
        except ValueError:
            return alert(
                self, "Confira a URL de vídeo e use o mesmo IP do aparelho ONVIF."
            )
        Player(
            self,
            dict(
                name=self.name.text().strip() or "Teste de conexão",
                url=url,
                user=self.user.text(),
                pw=self.pw.text(),
            ),
        ).exec()

    def check_host(self, url):
        if self.addr() and urlsplit(self.addr()).hostname != urlsplit(url).hostname:
            raise ValueError

    def submit(self):
        try:
            url = endpoint(self.url.text())
            device = self.addr()
            self.check_host(url)
        except Exception:
            return alert(
                self,
                "Informe a URL de vídeo com o mesmo IPv4 local do aparelho. Use os campos separados para usuário e senha.",
            )
        self.value = dict(
            id=self.item.get("id", uuid.uuid4().hex),
            name=self.name.text().strip() or "Câmera · " + urlsplit(url).hostname,
            url=url,
            user=self.user.text(),
            pw=self.pw.text(),
            device=device,
            record=self.record.isChecked(),
        )
        self.accept()


class Archive(QDialog):
    """Read-only view of tracks offered by the remote appliance."""

    def __init__(self, parent, s):
        super().__init__(parent)
        self.s = s
        self.setWindowTitle("Gravações no aparelho")
        self.resize(655, 300)
        b = QVBoxLayout(self)
        b.addWidget(label("Cartão ou SSD do NVR", "title"))
        b.addWidget(
            label(s["name"] + "   •   " + str(urlsplit(s["device"]).hostname), "sub")
        )
        self.track = QComboBox()
        self.start = QDateTimeEdit(QDateTime.currentDateTime().addSecs(-3600))
        self.start.setCalendarPopup(True)
        self.start.setDisplayFormat("dd/MM/yyyy HH:mm:ss")
        b.addWidget(label("Gravação disponível no aparelho"))
        b.addWidget(self.track)
        b.addLayout(row(label("Início no horário deste PC"), self.start))
        self.msg = label("Consultando serviços de gravação…", "sub")
        self.msg.setWordWrap(True)
        b.addWidget(self.msg)
        self.play = btn("Reproduzir", self.playback, True)
        self.play.setEnabled(False)
        b.addLayout(row(None, btn("Fechar", self.close), self.play))
        self.results = queue.Queue()
        self.timer = tick(self, self.receive)
        threading.Thread(target=self.query, daemon=True).start()

    def query(self):
        try:
            entries = Camera(
                self.s["device"], self.s["user"], self.s["pw"]
            ).list_sources(True)
            self.results.put(
                (
                    entries,
                    "O aparelho não ofereceu gravações RTSP. Confira os serviços ONVIF Recording e Replay.",
                )
            )
        except PermissionError:
            self.results.put(
                (
                    [],
                    "A conta local não teve acesso. Confira as permissões e o relógio do aparelho.",
                )
            )
        except Exception:
            self.results.put(
                (
                    [],
                    "Consulta indisponível. Verifique a rede e o suporte a ONVIF Recording e Replay. Você pode abrir um arquivo exportado.",
                )
            )

    def receive(self):
        if self.results.empty():
            return
        self.timer.stop()
        entries, msg = self.results.get()
        for name, url in entries:
            if url.startswith("rtsp://"):
                self.track.addItem(name, url)
        self.play.setEnabled(self.track.count() > 0)
        self.msg.setText(
            "Recurso experimental. Selecione o canal correto e confira o horário na imagem."
            if self.track.count()
            else msg
        )

    def playback(self):
        Player(
            self,
            dict(self.s, url=self.track.currentData(), name=self.track.currentText()),
            self.start.dateTime().toPython().astimezone(),
        ).exec()


class Tile(QFrame):
    def __init__(self, app, s):
        super().__init__()
        self.setObjectName("tile")
        self.setMinimumSize(365, 255)
        if "capture" in s:
            from extras import WindowFeed
            self.feed = WindowFeed(s, VIDEOS / s["id"], s["capture"])
            s["capture"].sink.videoFrameChanged.connect(self.feed.receive)
        else:
            self.feed = Feed(s, VIDEOS / s["id"])
        b = QVBoxLayout(self)
        self.status = label("", "sub")
        self.status.setWordWrap(True)
        self.status.setMinimumWidth(182)
        self.rec = btn("Gravar", lambda: app.record(self, s))
        self.rec.setCheckable(True)
        self.rec.setChecked(self.feed.record)
        self.pic = screen()
        self.pic.mouseDoubleClickEvent = lambda _: Player(app, s, live=self.feed).exec()
        b.addLayout(
            row(
                label(s["name"]),
                None,
                label("Janela") if "capture" in s else
                btn("Reconectar", lambda: app.reconnect(s)) if s.get("v380") else
                btn("Configurar", lambda: app.setup(s)),
                btn("×", lambda: app.remove(s)),
            )
        )
        b.addWidget(self.pic, 1)
        b.addLayout(
            row(
                self.status,
                None,
                self.rec,
                btn("Ampliar", lambda: Player(app, s, live=self.feed).exec()),
            )
        )
        self.feed.start()

    def refresh(self):
        f = self.feed
        if f.active:
            show_image(self.pic, f.image)
        else:
            self.pic.setText(f.state)
        self.rec.setChecked(f.record)
        self.rec.setText("Parar" if f.record else "Gravar")
        self.status.setText(
            f.error
            or ("● REC  " if f.recording else "● Janela  " if f.active and "capture" in f.source else "● Ao vivo  " if f.active else "")
            + (f.state if f.active else "Offline")
        )
        self.status.setStyleSheet(
            "color:"
            + (
                "#ff9985"
                if f.error or f.recording
                else "#60dfbf"
                if f.active
                else "#a1b2c7"
            )
        )


class MobileDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("SafeCam • Android")
        self.resize(510, 315)
        self.session = None
        b = QVBoxLayout(self)
        b.addWidget(label("Assistir no Android", "title"))
        b.addWidget(
            label(
                "Escolha o IP deste PC na rede de casa. No celular, abra SafeCam e digite esse IP. A sessão compartilha todos os canais atuais, sem áudio.",
                "sub",
            )
        )
        self.ips = QComboBox()
        for ip in QNetworkInterface.allAddresses():
            if ip.toIPv4Address() and lan(ip.toString()):
                self.ips.addItem(ip.toString())
        self.ips.setEditable(True)
        self.status = label("Ative somente em uma rede de confiança.", "sub")
        self.status.setWordWrap(True)
        self.code = label("", "logo")
        self.go = btn("Iniciar sessão", self.begin, True)
        self.allow = btn("Códigos iguais • autorizar", self.approve, True)
        self.allow.hide()
        b.addWidget(self.ips)
        b.addWidget(self.status)
        b.addWidget(self.code)
        b.addLayout(row(btn("Encerrar", self.close), None, self.go, self.allow))
        self.timer = tick(self, self.refresh)
        self.finished.connect(self.shutdown)

    def begin(self):
        feeds = [
            (s["name"], self.parent().tiles[s["id"]].feed) for s in self.parent().items
        ]
        if not 1 <= len(feeds) <= 32:
            return alert(self, "Cadastre de 1 a 32 canais primeiro.")
        try:
            ip = self.ips.currentText().strip()
            if not lan(ip):
                raise ValueError
            self.session = Viewer(ip, feeds)
            self.session.start()
        except Exception:
            return alert(
                self, "Confira o IP da rede local e a disponibilidade da porta 48765."
            )
        self.go.hide()
        self.ips.setEnabled(False)

    def approve(self):
        if self.session and self.session.code:
            self.session.approved.set()

    def refresh(self):
        v = self.session
        if not v:
            return
        self.status.setText(v.status)
        ask = bool(v.code and v.is_alive() and not v.approved.is_set())
        self.allow.setVisible(ask)
        self.code.setText(v.code if ask else "")
        if not v.is_alive():
            self.go.show()
            self.ips.setEnabled(True)
            self.session = None

    def shutdown(self, *_):
        if self.session:
            self.session.close()
        self.timer.stop()
        self.deleteLater()


class Connect(QWidget):
    def __init__(self, home):
        super().__init__()
        self.home = home
        self.inbox = queue.Queue()
        self.busy = False
        self.host_url = ""
        self.check_id = 0
        self.last_check = None
        self.router_id = 0
        self.testing = []
        self.scan_running = False
        self.serial = 0
        self.events = tick(self, self.poll, 100)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 8, 0, 8)
        layout.setSpacing(18)
        left, right = QFrame(), QFrame()
        for frame in (left, right):
            frame.setObjectName("tile")
        layout.addWidget(left, 5)
        layout.addWidget(right, 6)
        a = QVBoxLayout(left)
        b = QVBoxLayout(right)
        for box in [a, b]:
            box.setContentsMargins(20, 19, 20, 19)
            box.setSpacing(12)
        a.addLayout(
            row(label("Na sua rede", "title"), None, btn("Buscar de novo", self.scan))
        )
        self.summary = label("", "sub")
        self.summary.setWordWrap(True)
        a.addWidget(self.summary)
        self.routes = []
        self.native_error = False
        self.onvif_count = self.native_count = 0
        self.ips = []
        self.networks = []
        self.network_info = label("", "sub")
        self.network_info.setWordWrap(True)
        a.addWidget(self.network_info)
        self.devices = QListWidget()
        self.devices.setSpacing(3)
        self.devices.currentItemChanged.connect(self.select)
        a.addWidget(self.devices, 1)
        self.hint = label("", "sub")
        self.hint.setWordWrap(True)
        a.addWidget(self.hint)
        self.router_btn = btn("Painel do roteador", self.open_router)
        self.import_btn = btn("Colar lista", self.import_clients)
        a.addLayout(row(self.router_btn, self.import_btn))
        b.addWidget(label("Conectar câmera", "title"))
        self.window_btn = btn("Capturar janela do PC", home.share_window)
        self.yoosee = btn("Yoosee", lambda: self.brand(2))
        self.v380_btn = btn("V380", lambda: self.brand(1))
        self.check_btn = btn("Testar IP", self.check_ip)
        b.addLayout(row(self.yoosee, self.v380_btn, self.check_btn))
        self.mode = QComboBox()
        self.mode.addItems(["ONVIF • câmera ou gravador", "V380 • RTSP", "Yoosee • RTSP", "Endereço de vídeo • RTSP ou MJPEG", "V380 • protocolo local (experimental)", "Yoosee • ONVIF 5000"])
        self.mode.currentIndexChanged.connect(self.change)
        b.addWidget(self.mode)
        self.address = line("IP do aparelho, se não aparecer na lista")
        self.address.textEdited.connect(self.edited)
        self.address.setClearButtonEnabled(True)
        self.name = line("Nome opcional")
        b.addWidget(self.address)
        self.diagnosis = label("", "sub")
        self.diagnosis.setWordWrap(True)
        self.diagnosis.hide()
        b.addWidget(self.diagnosis)
        self.ident = line("ID numérico da câmera no V380")
        self.ident.setMaxLength(10)
        b.addWidget(self.ident)
        self.stream = line("Endereço de vídeo sem usuário ou senha")
        self.stream.textEdited.connect(self.stream_changed)
        b.addWidget(self.stream)
        self.user = line("Usuário local, se exigido")
        self.pw = line("Senha de vídeo, se exigida")
        self.pw.setEchoMode(QLineEdit.Password)
        self.vault = btn("Usar senha", self.pick_password)
        b.addLayout(row(self.pw, self.vault))
        self.more = QPushButton("Mais opções")
        self.more.setCheckable(True)
        self.more.toggled.connect(self.credentials)
        self.pw.textChanged.connect(self.credentials)
        b.addWidget(self.user)
        self.help = label("", "sub")
        self.help.setWordWrap(True)
        b.addWidget(self.help)
        self.rec = QCheckBox("Também gravar no computador")
        self.low = QCheckBox("Usar vídeo leve")
        b.addWidget(self.more)
        b.addWidget(self.name)
        b.addLayout(row(self.rec, self.low, None))
        self.go = btn("Conectar", self.connect_camera, True)
        b.addWidget(self.go)
        self.msg = label("", "sub")
        self.msg.setWordWrap(True)
        b.addWidget(self.msg)
        b.addStretch()
        b.addLayout(row(btn("Configuração avançada", home.setup), self.window_btn, None))
        self.controls = [
            self.mode,
            self.address,
            self.name,
            self.user,
            self.pw,
            self.vault,
            self.rec,
            self.low,
            self.devices,
            self.stream,
            self.ident,
            self.more,
            self.window_btn, self.yoosee, self.v380_btn, self.check_btn,
            self.router_btn,
            self.import_btn,
        ]
        self.instructions = ""
        self.address.textChanged.connect(self.clear_check)
        self.address.textChanged.connect(self.credentials)
        self.stream.textChanged.connect(self.credentials)
        self.change()
        self.pw.returnPressed.connect(self.connect_camera)

    def credentials(self, *_):
        direct = self.mode.currentIndex() == 3
        try:
            host = urlsplit(endpoint(self.stream.text())).hostname if direct else self.address.text().strip()
            ready = lan(local(host))
        except (TypeError, ValueError):
            ready = False
        mode = self.mode.currentIndex()
        extra = self.more.isChecked()
        for w in (self.pw, self.vault, self.go, self.more):
            w.setVisible(ready)
        self.more.setText("Menos opções" if extra else "Mais opções")
        self.name.setVisible(ready and extra)
        self.rec.setVisible(ready and (extra or self.rec.isChecked()))
        self.low.setVisible(ready and (extra or self.low.isChecked()) and mode in (1, 2, 4))
        self.user.setVisible(ready and (extra or mode == 4 or bool(self.pw.text()) or bool(self.user.text())))
        self.ident.setVisible(ready and mode == 4)
        self.check_btn.setVisible(ready and not direct)
        if not ready:
            self.help.setText("Cole o endereço local do vídeo, sem usuário e senha." if direct else
                              "Selecione o IP da câmera ou digite o endereço exibido no aplicativo dela. " + (self.instructions if self.mode.currentIndex() else "O acesso ao roteador é opcional."))
        else:
            self.help.setText(self.instructions)


    pick_password = Setup.pick_password

    def invalidate(self, *_):
        self.msg.setText("")

    def change(self, *_):
        i = self.mode.currentIndex()
        self.user.clear()
        self.pw.clear()
        self.check_btn.setVisible(i != 3)
        self.diagnosis.setVisible(i != 3 and bool(self.diagnosis.text()))
        self.stream.setVisible(i == 3)
        self.address.setVisible(i != 3)
        self.address.setPlaceholderText("IP da câmera ou do gravador")
        self.go.setText(["Conectar e abrir canais", "Conectar V380", "Conectar Yoosee", "Abrir vídeo", "Conectar V380 por ID", "Conectar Yoosee por ONVIF"][i])
        self.instructions = (
            [
                "Confirme o IP. Use apenas a conta de vídeo da câmera, se exigida.",
                "Confira no V380 se o vídeo local está habilitado. Este modo usa RTSP sem exigir ONVIF. Algumas câmeras-lâmpada só funcionam no app de fábrica.",
                "Yoosee → Configurações → Mais → Conexão NVR. Ative o vídeo local e use a senha RTSP criada lá. Não precisa de gravador.",
                "Cole a URL local da câmera ou do NVR. Informe a conta de vídeo nos campos acima, se necessária.",
                "Confira o ID no V380. Use apenas a conta local da câmera em uma rede de confiança. Senha de até 15 bytes. Sem ONVIF.",
                "Para câmeras Yoosee com Conexão NVR ativa. Use a conta de vídeo definida no aplicativo. O SafeCam solicita os canais diretamente pela porta 5000.",
            ][i]
        )
        self.credentials()
        self.invalidate()

    def open_router(self):
        choices = list(dict.fromkeys(r[1] for r in self.routes))
        if len(choices) == 1:
            value = choices[0]
        else:
            value, ok = QInputDialog.getItem(
                self, "Roteador", "Qual é o IP local do seu roteador?", choices, 0, True
            )
            if not ok:
                return
        try:
            ip = local(value.strip())
            if not lan(ip) or ip in self.ips or (self.networks and not any(
                    ipaddress.IPv4Address(ip) in n for n in self.networks)):
                raise ValueError
        except ValueError:
            self.hint.setText("Escolha o endereço local do roteador desta rede.")
            return
        self.router_id += 1
        token, q = self.router_id, self.inbox
        self.router_btn.setEnabled(False)
        self.hint.setText(f"Consultando o painel em {ip} sem enviar senha…")

        def check():
            try:
                result = router_page(ip)
            except Exception:
                result = ""
            q.put(("router", (token, result)))

        threading.Thread(target=check, daemon=True).start()

    def clear_check(self, *_):
        self.check_id += 1
        self.last_check = None
        self.diagnosis.clear()
        self.diagnosis.hide()
        self.check_btn.setEnabled(not self.busy)

    def brand(self, mode):
        if mode == 1 and self.ident.text():
            mode = 4
        if mode == 2 and self.last_check:
            rtsp, ports = self.last_check
            if rtsp not in ("auth", "rtsp") and ports[5000] == "onvif":
                mode = 5
        self.mode.setCurrentIndex(mode)
        if not self.address.text():
            self.address.setFocus()
        else:
            self.pw.setFocus()

    def check_ip(self):
        if self.busy:
            return
        try:
            ip = local(self.address.text().strip())
            if not lan(ip) or ip in self.ips or ip in {r[1] for r in self.routes}:
                raise ValueError
        except ValueError:
            self.msg.setText("Selecione o IP da câmera ou digite o IP local indicado no app dela.")
            return
        self.clear_check()
        if not self.devices.currentItem() or not self.devices.currentItem().data(Qt.UserRole):
            self.host_url = ""
        self.msg.clear()
        self.diagnosis.setText(f"Verificando vídeo local em {ip} sem enviar senha…")
        self.diagnosis.show()
        self.check_btn.setEnabled(False)
        token, q = self.check_id, self.inbox

        def check():
            try:
                result = camera_check(ip)
            except Exception:
                result = None
            q.put(("check", (token, ip, result)))

        threading.Thread(target=check, daemon=True).start()

    def checked(self, token, ip, result):
        if token != self.check_id or self.address.text().strip() != ip:
            return
        self.check_btn.setEnabled(not self.busy)
        self.last_check = result
        if not result:
            self.diagnosis.setText("Não foi possível concluir o teste. Tente novamente.")
            return
        rtsp, ports = result
        found = [port for port, status in ports.items() if status == "onvif"]
        video = rtsp in ("rtsp", "auth")
        detail = {"rtsp":"RTSP respondeu", "auth":"RTSP exige acesso",
                  "timeout":"RTSP sem resposta", "refused":"RTSP recusado",
                  "other":"Resposta diferente de RTSP"}[rtsp]
        detail += "  •  " + ("ONVIF em " + ", ".join(map(str, found)) if found else "ONVIF não confirmado")
        item = self.devices.currentItem()
        if item and item.data(Qt.UserRole + 2) == ip and not item.data(Qt.UserRole + 3):
            item.setText(ip + "   •   " + ("ONVIF" if found else "RTSP" if video else "Vídeo não confirmado"))
        mode = self.mode.currentIndex()
        if not self.busy and not self.host_url and found:
            self.host_url = f"http://{ip}:{found[0]}/onvif/device_service"
        if mode == 2 and not video and ports[5000] == "onvif" and not self.pw.text() and not self.busy:
            self.mode.setCurrentIndex(5)
        if mode == 0 and video and not found:
            detail += ". Escolha Yoosee ou V380 para conectar por RTSP."
        elif not found and not video:
            if ports[5000] == "auth":
                detail += ". A porta 5000 exige acesso. Se for Yoosee, escolha Yoosee • ONVIF 5000."
            else:
                detail += ". Confira o IP e o acesso local no app da câmera."
        self.diagnosis.setText(detail)
        self.diagnosis.setVisible(mode != 3)

    def import_clients(self):
        text, ok = QInputDialog.getMultiLineText(
            self, "Aparelhos do roteador",
            "Cole a lista de clientes. Só os IPs da rede local serão usados. Não cole senhas."
        )
        if ok:
            count = self.add_clients(text, "Roteador")
            if count:
                self.summary.setText(f"Anúncios V380 • {self.native_count}   ONVIF • {self.onvif_count}   Outros IPs • {self.devices.count() - self.onvif_count - self.native_count}")
            self.hint.setText(f"Novos endereços locais adicionados • {count}. Selecione apenas um aparelho que você reconheça." if count else "Nenhum IP local novo. Confira a rede e se o endereço já aparece na lista.")

    def add_clients(self, text, source):
        excluded = set(self.ips) | {r[1] for r in self.routes}
        for i in range(self.devices.count()):
            item = self.devices.item(i)
            excluded.add(item.data(Qt.UserRole + 2) or urlsplit(item.data(Qt.UserRole)).hostname)
        candidates = client_addresses(text, self.networks, excluded)
        candidates = [ip for ip in candidates if lan(ip)]
        for ip in candidates:
            item = QListWidgetItem(f"{ip}   •   Aparelho não identificado")
            item.setData(Qt.UserRole + 2, ip)
            self.devices.addItem(item)
        return len(candidates)

    def stream_changed(self, *_):
        self.user.clear()
        self.pw.clear()
        self.credentials()
        self.invalidate()

    def edited(self, *_):
        self.user.clear()
        self.pw.clear()
        self.name.clear()
        self.stream.clear()
        self.host_url = ""
        self.ident.clear()
        self.devices.clearSelection()
        self.devices.setCurrentRow(-1)
        self.credentials()
        self.invalidate()

    def select(self, item, *_):
        if not item or self.busy:
            return
        device = item.data(Qt.UserRole)
        ip = item.data(Qt.UserRole + 2) or urlsplit(device).hostname
        self.user.clear()
        self.pw.clear()
        self.more.setChecked(False)
        self.rec.setChecked(False)
        self.low.setChecked(False)
        self.stream.clear()
        self.ident.setText(item.data(Qt.UserRole + 3) or "")
        self.clear_check()
        self.host_url = device or ""
        self.address.setText(ip)
        self.name.setText(item.data(Qt.UserRole + 1) or "")
        if self.ident.text():
            self.mode.setCurrentIndex(4)
        elif self.mode.currentIndex() == 3 or (device and self.mode.currentIndex() == 0):
            self.mode.setCurrentIndex(0)
        self.msg.setText("Confirme o ID antes de conectar." if self.ident.text() else "Confirme o IP antes de informar a conta de vídeo.")
        self.credentials()
        if not device and not self.ident.text():
            self.check_ip()

    def scan(self):
        if self.scan_running or self.busy:
            return
        self.scan_running = True
        self.more.setChecked(False)
        self.rec.setChecked(False)
        self.low.setChecked(False)
        self.router_id += 1
        self.clear_check()
        self.devices.clear()
        self.ident.clear()
        self.native_count = 0
        self.native_error = False
        self.host_url = ""
        self.pw.clear()
        self.user.clear()
        self.stream.clear()
        self.name.clear()
        self.address.clear()
        self.routes = []
        self.network_info.clear()
        self.import_btn.setEnabled(False)
        self.router_btn.setEnabled(False)
        self.summary.setText("Buscando câmeras e gravadores…")
        self.hint.setText("Os aparelhos que anunciarem vídeo na rede aparecerão aqui.")
        ips = [
            ip.toString()
            for ip in QNetworkInterface.allAddresses()
            if ip.toIPv4Address() and lan(ip.toString())
        ]
        self.ips = ips
        self.networks = [
            ipaddress.IPv4Network((entry.ip().toString(), entry.prefixLength()), strict=False)
            for adapter in QNetworkInterface.allInterfaces()
            for entry in adapter.addressEntries()
            if entry.ip().toString() in ips and 0 < entry.prefixLength() <= 30
        ]
        q = self.inbox
        networks = list(self.networks)

        def work():
            try:
                v380.discover(networks, lambda ip, ident: q.put(("v380", (ip, ident))))
            except OSError:
                q.put(("v380_error", None))
            try:
                nearby(ips, lambda url, name: q.put(("device", (url, name))))
                ok = True
            except Exception:
                ok = False
            try:
                routes, neighbors = windows_network(ips)
            except Exception:
                routes, neighbors = [], []
            q.put(("network", (routes, neighbors)))
            q.put(("done", ok))

        threading.Thread(target=work, daemon=True).start()

    def connect_camera(self):
        if self.busy:
            return
        i = self.mode.currentIndex()
        try:
            if i == 3:
                url = endpoint(self.stream.text().strip())
                ip = local(urlsplit(url).hostname)
            else:
                ip = local(self.address.text().strip())
            if not lan(ip):
                raise ValueError
        except (TypeError, ValueError):
            self.msg.setText(
                "Use uma URL RTSP ou HTTP local sem credenciais." if i == 3 else "Selecione um aparelho ou informe o IP local exibido pelo roteador."
            )
            return
        if i == 0 and not self.host_url and self.last_check and self.last_check[0] in ("rtsp", "auth"):
            self.msg.setText("O serviço RTSP respondeu. Escolha Yoosee, V380 ou Endereço de vídeo antes de conectar.")
            return
        if i == 4:
            try:
                v380.login_packet(self.ident.text(), self.user.text().strip(), self.pw.text())
            except v380.CameraError as error:
                self.msg.setText(str(error))
                return
        device = (self.host_url if i == 0 and urlsplit(self.host_url).hostname == ip else "") or (
            f"http://{ip}/onvif/device_service" if i == 0 else ""
        )
        if i == 5:
            device = f"http://{ip}:5000/onvif/device_service"
        if not self.user.text().strip() and self.pw.text():
            self.user.setFocus()
            self.msg.setText("Para usar esta senha, informe o usuário local da câmera ou escolha uma conta salva.")
            return
        if not self.check_btn.isEnabled() and i == 0:
            self.msg.setText("Aguarde o resultado de Testar IP antes de conectar por ONVIF.")
            return
        if not self.check_btn.isEnabled():
            self.clear_check()
        self.busy = True
        self.serial += 1
        serial = self.serial
        self.go.setEnabled(False)
        for w in self.controls:
            w.setEnabled(False)
        self.msg.setText("Consultando os canais…" if i in (0,5) else "Testando o vídeo…")
        title = self.name.text().strip() or (
            ["Câmera", "V380", "Yoosee", "Vídeo", "V380", "Yoosee"][i] + " · " + ip.split(".")[-1]
        )
        self.config = dict(
            name=title,
            device=device,
            user=self.user.text().strip(),
            pw=self.pw.text(),
            record=self.rec.isChecked(),
        )
        if i == 4:
            self.config.update(v380=self.ident.text(), low=self.low.isChecked())
            self.begin([(title, f"v380://{ip}/{self.ident.text()}")])
            return
        if i == 3:
            self.begin([(title, url)])
            return
        if i in (1, 2):
            url = camera_url(["", "V380", "Yoosee"][i], ip, self.low.isChecked())
            self.begin([(title, url)])
            return
        config = self.config.copy()
        q = self.inbox

        def query():
            try:
                cam = Camera(device, config["user"], config["pw"])
                with cam.http:
                    entries = cam.list_sources(grouped=True)
                q.put(("channels", (serial, entries, "")))
            except PermissionError:
                q.put(
                    (
                        "channels",
                        (
                            serial,
                            [],
                            "Acesso negado. Confira o usuário e a senha de vídeo no aparelho.",
                        ),
                    )
                )
            except Exception:
                q.put(
                    (
                        "channels",
                        (
                            serial,
                            [],
                            "Não foi possível obter canais ONVIF. Clique em Testar IP ou escolha Yoosee ou V380 para usar o vídeo local.",
                        ),
                    )
                )

        threading.Thread(target=query, daemon=True).start()

    def begin(self, entries):
        if not entries:
            return self.finish(
                "Nenhum canal de vídeo foi publicado. Confira se o aparelho oferece vídeo local."
            )
        known = {s["url"] for s in self.home.items}
        self.testing = []
        self.accepted = []
        self.failures = []
        self.waiting = []
        for n, (profile, url) in enumerate(entries, 1):
            if url in known:
                continue
            known.add(url)
            title = self.config["name"]
            if len(entries) > 1:
                title += f" • {n:02} {profile[:20]}"
            self.waiting.append(
                dict(self.config, name=title, id=uuid.uuid4().hex, url=url)
            )
        if not self.waiting:
            return self.finish("Esses canais já estão no painel Ao vivo.")
        self.total = len(self.waiting)
        self.step()

    def step(self):
        for pair in list(self.testing):
            s, f, started = pair
            if (
                f.image is not None
                or not f.is_alive()
                or time.monotonic() - started > 24
            ):
                f.stop.set()
                self.testing.remove(pair)
                if f.image is not None:
                    self.accepted.append(s)
                else:
                    self.failures.append(f.state)
        while self.waiting and len(self.testing) < 4:
            s = self.waiting.pop(0)
            f = Feed(s)
            f.start()
            self.testing.append((s, f, time.monotonic()))
        if self.testing:
            self.msg.setText(
                f"Testando vídeo • {len(self.accepted)} de {self.total} com imagem"
            )
            return
        if not self.accepted:
            if self.failures and self.failures[0].startswith("V380"):
                return self.finish(self.failures[0])
            if "Acesso negado" in self.failures:
                return self.finish("Acesso negado. Confira a conta e a senha de vídeo.")
            if self.mode.currentIndex() == 2:
                return self.finish("Sem imagem da Yoosee. Confirme o IP e a Conexão NVR no celular. Se o vídeo local estiver ativo, tente Mais opções → Usar vídeo leve ou Yoosee • ONVIF 5000.")
            if self.mode.currentIndex() == 1:
                return self.finish("Sem imagem da V380. Se tiver o ID da câmera, selecione V380 • protocolo local e informe a conta local.")
            return self.finish("Sem imagem. Confira o endereço e o formato de vídeo oferecido pela câmera.")
        added = len(self.accepted)
        self.accepted.sort(key=lambda item: item["name"])
        self.home.items.extend(self.accepted)
        self.home.persist()
        self.finish("")
        self.pw.clear()
        self.name.clear()
        self.stream.clear()
        self.ident.clear()
        self.user.clear()
        self.address.clear()
        self.host_url = ""
        self.rec.setChecked(False)
        self.low.setChecked(False)
        self.more.setChecked(False)
        self.devices.setCurrentRow(-1)
        self.home.layout_tiles()
        if self.failures:
            alert(
                self,
                f"{added} de {self.total} canais com imagem. Os demais não foram salvos.",
            )

    def finish(self, message):
        self.busy = False
        self.go.setEnabled(True)
        self.config = {}
        for w in self.controls:
            w.setEnabled(True)
        if message.startswith("Acesso negado"):
            self.more.setChecked(True)
            self.user.setFocus()
        self.msg.setText(message)

    def cancel(self):
        self.router_id += 1
        self.clear_check()
        self.serial += 1
        for _, feed, _ in self.testing:
            feed.stop.set()
        self.testing = []
        self.waiting = []
        self.config = {}
        self.accepted = []
        self.user.clear()
        self.pw.clear()
        self.finish("")

    def poll(self):
        while not self.inbox.empty():
            kind, data = self.inbox.get()
            if kind == "check":
                self.checked(*data)
            elif kind == "router":
                token, url = data
                if token != self.router_id:
                    continue
                self.router_btn.setEnabled(not self.busy)
                if url == "certificate":
                    self.hint.setText("O certificado do painel não pôde ser validado. Consulte a operadora. O painel é opcional.")
                elif not url:
                    self.hint.setText("O painel não respondeu por HTTPS ou HTTP. Use o IP no aplicativo da câmera. O painel é opcional.")
                elif QDesktopServices.openUrl(QUrl(url)):
                    self.hint.setText("Painel solicitado no navegador. A lista de clientes é opcional.")
                else:
                    self.hint.setText("Não foi possível iniciar o navegador.")
            elif kind == "v380":
                ip, ident = data
                item = QListWidgetItem(f"V380 · ID …{ident[-4:]}    •    {ip}")
                item.setData(Qt.UserRole + 2, ip)
                item.setData(Qt.UserRole + 3, ident)
                self.devices.addItem(item)
                self.native_count += 1
            elif kind == "v380_error":
                self.native_error = True
                self.summary.setText("Busca V380 indisponível • consultando ONVIF…")
            elif kind == "device":
                url, title = data
                item = QListWidgetItem(
                    (title or "Dispositivo ONVIF")
                    + "     •     "
                    + urlsplit(url).netloc
                )
                item.setData(Qt.UserRole, url)
                item.setData(Qt.UserRole + 1, title)
                self.devices.addItem(item)
                self.summary.setText(f"Encontrados até agora: {self.devices.count()}")
            elif kind == "network":
                self.routes, neighbors = data
                self.onvif_count = self.devices.count() - self.native_count
                self.add_clients(" ".join(neighbors), "Windows")
                gateways = list(dict.fromkeys(r[1] for r in self.routes))
                self.network_info.setText(
                    "Roteador provável • " + gateways[0] if len(gateways) == 1
                    else "Várias redes • escolha em Painel do roteador" if gateways
                    else "Roteador não identificado" if self.ips else "Sem rede IPv4 local detectada"
                )
            elif kind == "done":
                self.scan_running = False
                self.import_btn.setEnabled(not self.busy)
                self.router_btn.setEnabled(not self.busy)
                n = self.onvif_count
                unknown = self.devices.count() - n - self.native_count
                self.summary.setText(
                    ("V380 indisponível" if self.native_error else f"Anúncios V380 • {self.native_count}") +
                    (f"    |    ONVIF • {n}" if data else "    |    Busca ONVIF indisponível") +
                    (f"    |    Outros IPs • {unknown}" if unknown else "")
                )
                if n + self.native_count == 1 and not self.address.text() and not self.pw.text() and not self.busy and self.mode.currentIndex() == 0:
                    self.devices.setCurrentRow(0)
                self.hint.setText(
                    "Clique em um IP para testar o vídeo local sem enviar senha. A lista inclui outros aparelhos e registros antigos."
                    if self.devices.count() else
                    "Digite o IP mostrado pelo aplicativo da câmera e clique em Testar IP."
                )
            elif kind == "channels":
                serial, entries, err = data
                if serial == self.serial:
                    if err:
                        self.finish(err)
                    else:
                        self.begin(entries)
        if self.testing:
            self.step()


class Home(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"SafeCam {updater.VERSION}  •  Monitoramento local")
        self.restart = False
        self.updating = False
        self.results = queue.Queue()
        self.update_btn = btn("Atualizar", self.upgrade)
        self.update_btn.setShortcut("Ctrl+U")
        self.update_btn.setAccessibleName("Atualizar SafeCam")
        self.update_status = label("", "sub")
        self.update_status.setWordWrap(True)
        self.update_status.hide()
        self.update_btn.setToolTip("Ctrl+U • Verificar e instalar a versão assinada. O programa fecha e a gravação no computador para ao iniciar a instalação.")
        logo = QIcon(str(APP_DIR / "SafeCam.ico"))
        self.setWindowIcon(logo)
        badge = QLabel()
        badge.setPixmap(logo.pixmap(34, 34))
        self.resize(1160, 760)
        self.setMinimumSize(855, 560)
        self.tiles = {}
        self.jobs = []
        self.items = load()
        b = QVBoxLayout(self)
        b.setContentsMargins(22, 18, 22, 16)
        b.setSpacing(14)
        self.stack = QStackedWidget()
        self.count = label("", "sub")
        self.catalog_btn = btn("Senhas", lambda: open_catalog(self))
        self.live = btn("Ao vivo", lambda: self.page(0))
        self.hist = btn("Histórico", lambda: self.page(1))
        for button in (self.live, self.hist):
            button.setCheckable(True)
        b.addLayout(
            row(
                badge, label("SAFECAM", "logo"),
                self.live,
                self.hist,
                btn("Celular", self.open_mobile),
                self.catalog_btn,
                self.update_btn,
                None,
                self.count,
                btn("+ Câmeras", self.find_cameras, True),
            )
        )
        b.addWidget(self.update_status)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.board = QWidget()
        self.grid = QGridLayout(self.board)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(12)
        scroll.setWidget(self.board)
        self.stack.addWidget(scroll)
        self.empty = Connect(self)
        self.history = QWidget()
        h = QVBoxLayout(self.history)
        h.addWidget(label("Histórico de vídeo", "title"))
        self.filter = QComboBox()
        self.date = line("Data · AAAA-MM-DD")
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(lambda _: self.open_selected())
        self.files = []
        self.scan = queue.Queue()
        self.serial = 0
        self.scan_timer = tick(self, self.receive_files, 200)
        self.filter.currentIndexChanged.connect(self.filter_history)
        self.summary = label("", "sub")
        self.more = btn("Mais 200", self.more_files)
        self.more.hide()
        self.date.textChanged.connect(self.filter_history)
        h.addLayout(
            row(
                self.filter,
                self.date,
                btn("Atualizar", self.refresh_history),
                btn("Abrir arquivo do cartão", self.file),
            )
        )
        h.addLayout(row(self.summary, None, self.more))
        h.addWidget(self.list)
        h.addLayout(
            row(
                btn("Reproduzir", self.open_selected, True),
                btn("Exportar cópia", self.export),
                btn(
                    "Pasta de vídeos",
                    lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(VIDEOS))),
                ),
                None,
                btn("Consultar cartão / NVR", self.archive),
            )
        )
        h.addWidget(
            label(
                "Para consultar o aparelho, selecione uma câmera acima. Arquivos exportados do fabricante podem exigir conversão.",
                "sub",
            )
        )
        self.stack.addWidget(self.history)
        self.stack.addWidget(self.empty)
        b.addWidget(self.stack, 1)
        self.disk = label("", "sub")
        self.disk.setMinimumWidth(270)
        b.addLayout(
            row(
                label("Vídeo local   /   Sem envio para a nuvem", "sub"),
                None,
                self.disk,
            )
        )
        self.layout_tiles()
        self.page(0)
        self.timer = tick(self, self.refresh, 125)
        self.storage_timer = tick(self, self.space, 5000)
        self.space()
        if not self.items:
            self.empty.scan()

    def share_window(self):
        if self.empty.busy:
            return
        try:
            from window_input import WindowPicker
            picker = WindowPicker(self)
        except (ImportError, RuntimeError, OSError):
            return alert(self, "Captura indisponível. Esta função requer o módulo Qt Multimedia.")
        if picker.exec() and picker.capture and picker.add.isEnabled():
            self.items.append(picker.take(self))
            self.layout_tiles()
        else:
            picker.clear_capture()
        picker.deleteLater()

    def reconnect(self, s):
        self.discard(s)
        self.layout_tiles()

    def find_cameras(self):
        self.stack.setCurrentIndex(2)
        self.live.setChecked(False)
        self.hist.setChecked(False)
        self.empty.scan()

    def open_mobile(self):
        if not self.items:
            return alert(self, "Adicione uma câmera para assistir no celular.")
        d = MobileDialog(self)
        d.exec()

    def space(self):
        self.disk.setText(
            f"{shutil.disk_usage(VIDEOS).free / 1e9:.1f} GB livres   •   Reserva de 2 GB"
        )

    def page(self, index):
        if self.stack.currentIndex() == 2 and (self.items or index):
            self.empty.cancel()
        self.stack.setCurrentIndex(2 if index == 0 and not self.items else index)
        self.live.setChecked(index == 0)
        self.hist.setChecked(index == 1)
        if index:
            self.filter.clear()
            self.filter.addItem("Todas as câmeras", "")
            for s in self.items:
                self.filter.addItem(s["name"], s["id"])
            self.refresh_history()

    def layout_tiles(self):
        for i, s in enumerate(self.items):
            if s["id"] not in self.tiles:
                t = Tile(self, s)
                self.tiles[s["id"]] = t
                self.jobs.append(t.feed)
            self.grid.addWidget(self.tiles[s["id"]], i // 2, i % 2)
        self.page(0)

    def discard(self, s):
        t = self.tiles.pop(s["id"])
        t.feed.stop.set()
        if "capture" in s:
            s["capture"].close()
        self.grid.removeWidget(t)
        t.deleteLater()

    def persist(self):
        try:
            save([s for s in self.items if "capture" not in s])
        except OSError:
            alert(self, "Falha ao salvar a configuração neste computador.")

    def setup(self, s=None):
        if self.empty.busy:
            return
        d = Setup(self, s)
        if d.exec():
            if s:
                self.discard(s)
                self.items[self.items.index(s)] = d.value
            else:
                self.items.append(d.value)
            self.persist()
            self.layout_tiles()
        d.deleteLater()

    def remove(self, s):
        if confirm(self, "Remover o canal do painel? Os vídeos no PC serão mantidos."):
            self.discard(s)
            self.items.remove(s)
            self.persist()
            self.layout_tiles()

    def record(self, t, s):
        t.feed.error = ""
        s["record"] = t.feed.record = t.rec.isChecked()
        self.persist()

    def refresh(self):
        self.jobs = [job for job in self.jobs if job.is_alive()]
        online = sum(t.feed.active for t in self.tiles.values())
        self.count.setText(
            f"{online} de {len(self.items)} online" if self.items else ""
        )
        if self.stack.currentIndex() == 0:
            for t in self.tiles.values():
                t.refresh()

    def refresh_history(self):
        self.serial += 1
        self.summary.setText("Lendo pasta de vídeos…")

        def collect(serial):
            try:
                paths = sorted(
                    VIDEOS.glob("*/*.mkv"), key=lambda p: p.name, reverse=True
                )
            except OSError:
                paths = None
            self.scan.put((serial, paths))

        threading.Thread(target=collect, args=(self.serial,), daemon=True).start()

    def receive_files(self):
        while not self.scan.empty():
            serial, paths = self.scan.get()
            if serial != self.serial:
                continue
            if paths is None:
                self.summary.setText("Pasta de vídeos indisponível.")
                continue
            self.files = paths
            self.filter_history()

    def filter_history(self, *_):
        self.list.clear()
        uid = self.filter.currentData()
        prefix = self.date.text().strip()
        self.matches = [
            p
            for p in self.files
            if (not uid or p.parent.name == uid) and p.name.startswith(prefix)
        ]
        self.more_files()
        if self.list.count():
            self.list.setCurrentRow(0)

    def more_files(self):
        names = {s["id"]: s["name"] for s in self.items}
        begin = self.list.count()
        for path in self.matches[begin : begin + 200]:
            uid = path.parent.name
            text = f"{path.name[:10]}     {path.name[11:19].replace('-', ':')}      •      {names.get(uid, uid[:8])}"
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, str(path))
            self.list.addItem(item)
        self.more.setVisible(self.list.count() < len(self.matches))
        self.summary.setText(
            f"{self.list.count()} de {len(self.matches)} vídeos neste PC"
            if self.matches
            else "Sem arquivos finalizados. A gravação é dividida em blocos de cerca de um minuto."
        )

    def archive(self):
        s = next((s for s in self.items if s["id"] == self.filter.currentData()), None)
        if not s:
            return alert(self, "Selecione uma câmera ou canal no filtro.")
        if s.get("v380") or "capture" in s:
            return alert(self, "Este canal permite consultar apenas as gravações feitas neste PC.")
        if not s.get("device"):
            return alert(
                self,
                "Este canal só tem URL de vídeo. Em Configurar, informe o endereço ONVIF para consultar o aparelho.",
            )
        d = Archive(self, s)
        d.exec()
        d.deleteLater()

    def file(self):
        p, _ = QFileDialog.getOpenFileName(
            self,
            "Abrir vídeo",
            "",
            "Vídeos (*.mp4 *.mkv *.avi *.ts *.mov *.dav *.h264 *.h265);;Todos (*)",
        )
        if p:
            self.play(p)

    def play(self, p):
        Player(self, dict(file=True, url=p, name=Path(p).name)).exec()

    def open_selected(self):
        i = self.list.currentItem()
        if i and i.data(Qt.UserRole):
            self.play(i.data(Qt.UserRole))

    def export(self):
        i = self.list.currentItem()
        if not i or not i.data(Qt.UserRole):
            return
        p = Path(i.data(Qt.UserRole))
        dest, _ = QFileDialog.getSaveFileName(self, "Exportar", p.name, "Vídeo (*.mkv)")
        if dest:
            try:
                shutil.copyfile(p, dest)
            except OSError:
                alert(self, "Falha ao exportar a cópia.")

    def upgrade(self):
        if self.updating:
            return
        self.updating = True
        self.update_btn.setEnabled(False)
        self.update_status.setText(f"SafeCam {updater.VERSION}   •   Verificando atualizações…")
        self.update_status.show()

        def worker():
            try:
                if hasattr(updater, "Installer"):
                    result = updater.update(APP_DIR, lambda text: self.results.put(("progress", text)))
                else:
                    result = updater.update(APP_DIR)
            except Exception as error:
                result = updater.describe(error)
            self.results.put(result)

        threading.Thread(target=worker, daemon=True).start()
        QTimer.singleShot(250, self.finish_upgrade)

    def finish_upgrade(self):
        if self.results.empty() or QApplication.activeModalWidget():
            QTimer.singleShot(150, self.finish_upgrade)
            return
        result = self.results.get()
        while isinstance(result, tuple) and result[0] == "progress":
            self.update_status.setText(result[1])
            if self.results.empty():
                QTimer.singleShot(150, self.finish_upgrade)
                return
            result = self.results.get()
        self.updating = False
        self.update_btn.setEnabled(True)
        self.update_btn.setText("Atualizar")
        if hasattr(updater, "Installer") and isinstance(result, updater.Installer):
            try:
                result.launch()
            except Exception as error:
                self.update_status.setText(updater.describe(error))
                return
            self.close()
        elif result is True:
            self.restart = True
            self.close()
        elif result is False:
            self.update_status.setText(f"SafeCam {updater.VERSION}   •   Nenhuma atualização disponível.")
        else:
            self.update_status.setText(result)

    def closeEvent(self, e):
        if self.updating:
            e.ignore()
            return
        self.empty.cancel()
        for s in self.items:
            if "capture" in s:
                s["capture"].close()
        for job in self.jobs:
            job.stop.set()
        self.timer.stop()
        for job in self.jobs:
            job.join(0.35)
        e.accept()


if __name__ == "__main__":
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ThiagoVilar.SafeCam")
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(str(APP_DIR / "SafeCam.ico")))
    app.setStyle("Fusion")
    app.setStyleSheet(CSS)
    VIDEOS.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(ROOT / "app.lock"))
    if not lock.tryLock(100):
        alert(None, "O SafeCam já está aberto ou a pasta local está indisponível.")
        sys.exit(1)
    try:
        home = Home()
    except Exception:
        alert(
            None,
            "Não foi possível carregar os canais. Confira a conta do Windows e a pasta SafeApp em LOCALAPPDATA.",
        )
        raise
    home.show()
    code = app.exec()
    for job in home.jobs:
        job.join(13)
    lock.unlock()
    if home.restart:
        try:
            subprocess.Popen([sys.executable, "-B", "-X", "utf8", str(APP_DIR / "main.py")], cwd=APP_DIR)
        except OSError:
            alert(None, "Atualização instalada. Abra o SafeCam novamente.")
    sys.exit(code)
