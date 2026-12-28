import sys, uuid, threading, queue, shutil
from pathlib import Path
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
from devices import Camera, discover, endpoint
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
QListWidget::item:selected {background:#215452}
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
    QMessageBox.information(parent, "Safe App", t)


def confirm(parent, t):
    return QMessageBox.question(parent, "Safe App", t) == QMessageBox.Yes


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
        self.resize(980, 620)
        self.s = source
        self.live = live
        box = QVBoxLayout(self)
        self.pic = screen()
        box.addWidget(self.pic, 1)
        self.info = label("", "sub")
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
        if not self.live:
            self.feed.stop.set()

    def seek(self):
        self.feed.stop.set()
        self.feed = Feed(self.s, offset=self.bar.value())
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
        show_image(self.pic, f.image)
        self.info.setText(
            f.state
            + (
                f"   •   {int(f.position)} / {int(f.duration)} s"
                if self.s.get("file")
                else ""
            )
        )
        if not self.bar.isSliderDown():
            self.bar.setRange(0, int(f.duration))
            self.bar.setValue(int(f.position))

    def snap(self):
        im = self.feed.image
        if im is None:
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
        self.resize(660, 590)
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
        self.start = QDateTimeEdit(QDateTime.currentDateTime().addSecs(-3600))
        self.start.setDisplayFormat("dd/MM/yyyy HH:mm:ss")
        self.start.setCalendarPopup(True)
        self.msg = label(
            "Use Buscar na rede ou cole a URL de vídeo diretamente.", "sub"
        )
        self.search = btn("Buscar na rede", lambda: self.task("busca"))
        self.channels = btn("Canais ao vivo", lambda: self.task("canais"))
        self.history = btn("Cartão / NVR", lambda: self.task("histórico"))
        self.watch = btn("Reproduzir", self.play)
        self.watch.setEnabled(False)
        b.addWidget(self.name)
        b.addLayout(row(self.device, self.search))
        b.addLayout(row(self.user, self.pw))
        b.addLayout(row(self.channels, self.history, self.profiles))
        b.addLayout(row(label("Início local"), self.start, self.watch))
        self.msg.setWordWrap(True)
        b.addWidget(self.msg)
        b.addWidget(label("Endereço do vídeo ao vivo"))
        b.addWidget(self.url)
        b.addWidget(self.record)
        b.addWidget(
            label(
                "A consulta ao cartão ou SSD exige ONVIF Recording e Replay. A gravação no PC independe desses recursos.",
                "sub",
            )
        )
        b.addLayout(
            row(
                None,
                btn("Cancelar", self.reject),
                btn("Salvar canal", self.submit, True),
            )
        )
        self.results = queue.Queue()
        self.timer = tick(self, self.poll)
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)
        self.device.editTextChanged.connect(self.invalidate)
        self.archive = False

    def invalidate(self, *_):
        self.profiles.clear()
        self.watch.setEnabled(False)

    def addr(self):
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
        self.invalidate()
        for w in (
            self.search,
            self.channels,
            self.history,
            self.device,
            self.user,
            self.pw,
        ):
            w.setEnabled(False)
        self.msg.setText("Consultando a rede local…")

        def work():
            try:
                data = (
                    discover() if cam is None else cam.list_sources(kind == "histórico")
                )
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
            self.history,
            self.device,
            self.user,
            self.pw,
        ):
            w.setEnabled(True)
        self.archive = kind == "histórico"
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
        self.watch.setEnabled(self.archive)
        self.choose(0)
        self.msg.setText(
            "Escolha a gravação e a hora de início."
            if self.archive
            else "Selecione o perfil desejado e salve o canal."
        )

    def choose(self, i):
        if not self.archive and i >= 0:
            self.url.setText(self.profiles.itemData(i))

    def play(self):
        data = dict(
            name=self.profiles.currentText(),
            url=self.profiles.currentData(),
            user=self.user.text(),
            pw=self.pw.text(),
        )
        Player(self, data, self.start.dateTime().toPython().astimezone()).exec()

    def submit(self):
        try:
            url = endpoint(self.url.text())
            device = self.addr()
            if not self.name.text().strip():
                raise ValueError
        except Exception:
            return alert(
                self,
                "Informe nome e URL de vídeo com IPv4 local. Use os campos separados para usuário e senha.",
            )
        self.value = dict(
            id=self.item.get("id", uuid.uuid4().hex),
            name=self.name.text().strip(),
            url=url,
            user=self.user.text(),
            pw=self.pw.text(),
            device=device,
            record=self.record.isChecked(),
        )
        self.accept()


class Tile(QFrame):
    def __init__(self, app, s):
        super().__init__()
        self.setObjectName("tile")
        self.setMinimumSize(365, 255)
        self.feed = Feed(s, VIDEOS / s["id"])
        b = QVBoxLayout(self)
        self.status = label("", "sub")
        self.status.setWordWrap(True)
        self.status.setMinimumWidth(118)
        self.rec = btn("Gravar", lambda: app.record(self, s))
        self.rec.setCheckable(True)
        self.rec.setChecked(self.feed.record)
        self.pic = screen()
        self.pic.mouseDoubleClickEvent = lambda _: Player(app, s, live=self.feed).exec()
        b.addLayout(
            row(
                label(s["name"]),
                None,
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
            or ("● REC  " if f.recording else "● Ao vivo  " if f.active else "")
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


class Home(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Safe App  •  Monitoramento local")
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
        self.count.setMinimumWidth(135)
        self.live = btn("Ao vivo", lambda: self.page(0))
        self.hist = btn("Histórico", lambda: self.page(1))
        for button in (self.live, self.hist):
            button.setCheckable(True)
        b.addLayout(
            row(
                label("SAFE", "logo"),
                self.live,
                self.hist,
                None,
                self.count,
                btn("+ Adicionar", self.setup, True),
            )
        )
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.board = QWidget()
        self.grid = QGridLayout(self.board)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(12)
        scroll.setWidget(self.board)
        self.stack.addWidget(scroll)
        self.empty = QWidget()
        z = QVBoxLayout(self.empty)
        z.addStretch()
        for t, style in [
            ("Conecte sua primeira câmera", "title"),
            ("Busque câmeras ONVIF e canais do NVR ou use um endereço RTSP.", "sub"),
        ]:
            title = label(t, style)
            title.setAlignment(Qt.AlignCenter)
            z.addWidget(title)
        z.addLayout(
            row(None, btn("Buscar ou adicionar câmera", self.setup, True), None)
        )
        z.addStretch()
        self.history = QWidget()
        h = QVBoxLayout(self.history)
        h.addWidget(label("Histórico de vídeo", "title"))
        self.filter = QComboBox()
        self.date = line("Data · AAAA-MM-DD")
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(lambda _: self.open_selected())
        self.filter.activated.connect(lambda _: self.refresh_history())
        self.date.textChanged.connect(lambda _: self.refresh_history())
        h.addLayout(
            row(
                self.filter,
                self.date,
                btn("Atualizar", self.refresh_history),
                btn("Abrir arquivo do cartão", self.file),
            )
        )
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

    def space(self):
        self.disk.setText(
            f"{shutil.disk_usage(VIDEOS).free / 1e9:.1f} GB livres   •   Reserva de 2 GB"
        )

    def page(self, index):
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
        self.grid.removeWidget(t)
        t.deleteLater()

    def persist(self):
        try:
            save(self.items)
        except OSError:
            alert(self, "Falha ao salvar a configuração neste computador.")

    def setup(self, s=None):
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
        self.count.setText(f"{online} de {len(self.items)} online")
        if self.stack.currentIndex() == 0:
            for t in self.tiles.values():
                t.refresh()

    def refresh_history(self):
        self.list.clear()
        names = {s["id"]: s["name"] for s in self.items}
        for path in sorted(VIDEOS.glob("*/*.mkv"), key=lambda p: p.name, reverse=True):
            uid = path.parent.name
            if self.filter.currentData() and uid != self.filter.currentData():
                continue
            if not path.name.startswith(self.date.text().strip()):
                continue
            i = QListWidgetItem(
                path.name[:10]
                + "   "
                + path.name[11:19].replace("-", ":")
                + "     •     "
                + names.get(uid, uid[:8])
            )
            i.setData(Qt.UserRole, str(path))
            self.list.addItem(i)
        if not self.list.count():
            self.list.addItem(
                "Sem vídeos finalizados para esse filtro. Os blocos fecham após cerca de um minuto."
            )

    def archive(self):
        s = next((s for s in self.items if s["id"] == self.filter.currentData()), None)
        if not s:
            return alert(self, "Selecione uma câmera ou canal no filtro.")
        self.setup(s)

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

    def closeEvent(self, e):
        for job in self.jobs:
            job.stop.set()
        self.timer.stop()
        for job in self.jobs:
            job.join(0.35)
        e.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(CSS)
    VIDEOS.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(ROOT / "app.lock"))
    if not lock.tryLock(100):
        alert(None, "O Safe App já está aberto ou a pasta local está indisponível.")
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
    sys.exit(code)
