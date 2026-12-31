"""Explicit, per-session sharing of a vendor application's window."""
import time
import uuid
from PySide6.QtMultimedia import QWindowCapture, QMediaCaptureSession, QVideoSink
from PySide6.QtCore import QObject, QUrl, Qt, QTimer
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QComboBox)


class Capture(QObject):
    def __init__(self, parent):
        super().__init__(parent)
        self.session = QMediaCaptureSession(self)
        self.window = QWindowCapture(self)
        self.sink = QVideoSink(self)
        self.session.setWindowCapture(self.window)
        self.session.setVideoSink(self.sink)

    def close(self):
        self.window.stop()
        self.session.setVideoSink(None)
        self.session.setWindowCapture(None)
        self.deleteLater()


class WindowPicker(QDialog):
    def __init__(self, home):
        super().__init__(home)
        self.setWindowTitle("Safe App • Compartilhar janela")
        self.resize(680, 530)
        self.capture = None
        self.last = 0
        box = QVBoxLayout(self)
        heading = QLabel("Use a imagem do aplicativo oficial")
        heading.setObjectName("title")
        box.addWidget(heading)
        intro = QLabel("Abra a transmissão no PC e mantenha a janela visível. Toda a janela selecionada, inclusive menus e avisos, poderá aparecer no painel, nas gravações e na sessão do celular. Feche dados privados antes de continuar.")
        intro.setWordWrap(True)
        box.addWidget(intro)
        links = QHBoxLayout()
        for title, url in (("V380 • site oficial", "https://www.macro-video.com/en/support/support-download"),
                           ("Yoosee • site oficial", "https://www.yoosee.co/")):
            button = QPushButton(title)
            button.clicked.connect(lambda checked=False, site=url: QDesktopServices.openUrl(QUrl(site)))
            links.addWidget(button)
        box.addLayout(links)
        choose = QHBoxLayout()
        self.choices = QComboBox()
        self.choices.setMinimumContentsLength(18)
        self.choices.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.choices.currentIndexChanged.connect(self.clear_capture)
        choose.addWidget(self.choices, 1)
        for title, callback in (("Atualizar lista", self.refresh), ("Ver prévia", self.preview)):
            button = QPushButton(title)
            button.clicked.connect(callback)
            choose.addWidget(button)
        box.addLayout(choose)
        self.screen = QLabel()
        self.screen.setAlignment(Qt.AlignCenter)
        self.screen.setWordWrap(True)
        self.screen.setMinimumHeight(220)
        self.screen.setObjectName("screen")
        box.addWidget(self.screen, 1)
        self.name = QLineEdit()
        self.name.setPlaceholderText("Nome do canal (opcional)")
        self.name.setMaxLength(40)
        box.addWidget(self.name)
        self.add = QPushButton("Adicionar esta janela por esta sessão")
        self.add.setObjectName("primary")
        self.add.clicked.connect(self.accept)
        box.addWidget(self.add)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check)
        self.refresh()

    def clear_capture(self, *_):
        self.timer.stop()
        if self.capture:
            self.capture.close()
            self.capture = None
        self.add.setEnabled(False)
        self.screen.setText("Selecione a janela do vídeo e clique em Ver prévia.")

    def refresh(self):
        self.clear_capture()
        self.choices.clear()
        self.windows = [w for w in QWindowCapture.capturableWindows()
                        if w.isValid() and w.description() and not w.description().startswith("Safe App")]
        self.windows.sort(key=lambda w: not any(t in w.description().lower() for t in ("v380", "yoosee", "cms")))
        for w in self.windows:
            self.choices.addItem(w.description()[:90])
        if not self.windows:
            self.screen.setText("Nenhuma janela disponível. Abra o vídeo no aplicativo para Windows e atualize a lista.")

    def preview(self):
        if self.choices.currentIndex() < 0:
            return
        self.clear_capture()
        cap = self.capture = Capture(self)
        cap.window.setWindow(self.windows[self.choices.currentIndex()])
        cap.sink.videoFrameChanged.connect(self.display)
        self.screen.setText("Aguardando imagem…")
        self.last = time.monotonic()
        self.timer.start(500)
        cap.window.start()

    def display(self, frame):
        if not self.capture or self.sender() != self.capture.sink:
            return
        image = frame.toImage()
        if image.isNull():
            return
        self.last = time.monotonic()
        self.screen.setPixmap(QPixmap.fromImage(image.scaled(600, 250, Qt.KeepAspectRatio)))
        self.add.setEnabled(True)

    def check(self):
        if time.monotonic() - self.last > 4:
            self.add.setEnabled(False)
            self.screen.setText("Sem imagem. Restaure a janela original. Alguns aplicativos impedem a captura.")

    def take(self, home):
        self.timer.stop()
        cap, self.capture = self.capture, None
        cap.sink.videoFrameChanged.disconnect(self.display)
        cap.setParent(home)
        uid = uuid.uuid4().hex
        return dict(id=uid, name=self.name.text().strip() or "Janela de vídeo",
                    url="window:" + uid, record=False, capture=cap)
