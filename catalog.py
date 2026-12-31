"""Local Windows password catalog. Connecting always requires an explicit action."""
from pathlib import Path
from PySide6.QtWidgets import (QDialog, QLabel, QLineEdit, QVBoxLayout, QHBoxLayout,
    QPushButton, QListWidget, QMessageBox, QInputDialog, QFileDialog)
import storage


def button(text, fn, primary=False):
    b = QPushButton(text)
    b.setAutoDefault(False)
    b.clicked.connect(lambda: fn())
    if primary:
        b.setObjectName("primary")
    return b


class Entry(QDialog):
    def __init__(self, parent, entry):
        super().__init__(parent)
        self.setWindowTitle("SafeCam • Editar senha" if entry else "SafeCam • Nova senha")
        self.resize(410, 230)
        box = QVBoxLayout(self)
        box.setSpacing(12)
        self.secret = QLineEdit()
        self.secret.setEchoMode(QLineEdit.Password)
        self.secret.setPlaceholderText("Senha de vídeo" if not entry else "Deixe vazio para manter a senha")
        self.alias = QLineEdit(entry.get("label", ""))
        self.alias.setPlaceholderText("Apelido opcional")
        self.account = QLineEdit(entry.get("user", ""))
        self.account.setPlaceholderText("Usuário local, se necessário")
        self.alias.setMaxLength(60)
        self.entry = entry
        self.error = QLabel()
        for widget in (self.secret, self.alias, self.account, self.error):
            box.addWidget(widget)
        actions = QHBoxLayout()
        actions.addWidget(button("Cancelar", self.reject))
        actions.addWidget(button("Salvar", self.save, True))
        box.addLayout(actions)
        self.secret.returnPressed.connect(self.save)

    def save(self):
        password = self.secret.text() or self.entry.get("pw", "")
        if not password:
            self.error.setText("Informe a senha de vídeo.")
            return
        self.value = dict(label=self.alias.text().strip(), user=self.account.text().strip(), pw=password)
        self.accept()


class Catalog(QDialog):
    def __init__(self, parent, pick=False):
        super().__init__(parent)
        self.setWindowTitle("SafeCam • Catálogo de senhas")
        self.resize(510, 410)
        self.entries = storage.remembered()
        box = QVBoxLayout(self)
        box.setSpacing(12)
        title = QLabel("Catálogo de senhas")
        title.setObjectName("title")
        box.addWidget(title)
        info = QLabel("Salvas nesta conta do Windows. Alterar o catálogo não modifica os canais já cadastrados."
                      if storage.WINDOWS else "Fora do Windows, as senhas ficam disponíveis só nesta sessão.")
        info.setObjectName("sub")
        info.setWordWrap(True)
        box.addWidget(info)
        self.list = QListWidget()
        box.addWidget(self.list, 1)
        actions = QHBoxLayout()
        self.edit_btn = button("Editar", lambda: self.edit(True))
        self.remove_btn = button("Excluir", self.remove)
        actions.addWidget(button("+ Nova senha", self.edit, True))
        actions.addWidget(self.edit_btn)
        actions.addWidget(self.remove_btn)
        box.addLayout(actions)
        footer = QHBoxLayout()
        footer.addWidget(button("Importar .safe", self.import_file))
        footer.addStretch()
        footer.addWidget(button("Fechar", self.reject))
        self.use = button("Usar senha", self.choose, True)
        if pick:
            footer.addWidget(self.use)
            self.list.itemDoubleClicked.connect(lambda *_: self.choose())
        box.addLayout(footer)
        self.list.currentRowChanged.connect(self.selection)
        self.refresh(0)

    def selection(self, i):
        for widget in (self.edit_btn, self.remove_btn, self.use):
            widget.setEnabled(0 <= i < len(self.entries))

    def refresh(self, row):
        self.list.clear()
        for i, entry in enumerate(self.entries):
            self.list.addItem(f"{i+1:02}   " + (entry["label"] or "Senha local"))
        self.list.setCurrentRow(min(row, len(self.entries) - 1))
        self.selection(self.list.currentRow())

    def store(self, items, row):
        try:
            storage.remember(items)
        except Exception:
            QMessageBox.warning(self, "SafeCam", "Falha ao salvar. O catálogo anterior foi mantido.")
            return
        self.entries = items
        self.refresh(row)

    def choose(self):
        i = self.list.currentRow()
        if 0 <= i < len(self.entries):
            self.value = self.entries[i].copy()
            self.accept()

    def edit(self, existing=False):
        i = self.list.currentRow() if existing else len(self.entries)
        dialog = Entry(self, self.entries[i] if existing else {})
        if dialog.exec():
            items = self.entries.copy()
            items[i:i+1] = [dialog.value]
            self.store(items, i)
        dialog.secret.clear()
        dialog.deleteLater()

    def remove(self):
        i = self.list.currentRow()
        if i >= 0 and QMessageBox.question(self, "SafeCam", "Excluir esta senha do catálogo?") == QMessageBox.Yes:
            self.store(self.entries[:i]+self.entries[i+1:], i)

    def import_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Importar cofre", "", "Cofre (*.safe)")
        if not path:
            return
        pin, ok = QInputDialog.getText(self, "Abrir cofre", "Chave do documento", QLineEdit.Password)
        if not ok:
            return
        try:
            values = storage.open_vault(Path(path).read_bytes(), pin)
            items = self.entries.copy()
            for secret in values:
                if secret and not any(e["pw"] == secret for e in items):
                    items.append(dict(label="", user="", pw=secret))
        except Exception:
            QMessageBox.warning(self, "SafeCam", "Confira a chave do documento e o arquivo selecionado.")
            return
        self.store(items, len(self.entries))


def open_catalog(parent, pick=False):
    try:
        dialog = Catalog(parent, pick)
    except Exception:
        QMessageBox.warning(parent, "SafeCam", "Não foi possível abrir o catálogo nesta conta. Os dados foram preservados.")
        return
    try:
        if dialog.exec() and pick:
            return dialog.value
    finally:
        dialog.deleteLater()
