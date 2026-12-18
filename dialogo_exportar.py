"""
dialogo_exportar.py — Ventana de «Exportar» de la pestaña de medición.

Antes era una lista desplegable con un solo radio a la vez. Ahora ofrece,
además, «Exportar todo»: cada radio terminado va a su propio archivo,
nombrado con el identificador que se le dio al terminarlo.
"""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QComboBox, QDialog, QFormLayout, QGroupBox, QHBoxLayout, QLabel,
    QListWidget, QPushButton, QVBoxLayout,
)

from estilos import SECUNDARIO_QSS

# Formatos de «Exportar todo»: (texto, clave interna, extensión)
FORMATOS_TODO = [
    ("Tucson (.rwl)", "rwl", ".rwl"),
    ("Excel (.xlsx)", "xlsx", ".xlsx"),
    ("CSV (.csv)", "csv", ".csv"),
    ("CooRecorder (.pos)", "pos", ".pos"),
]

EN_PROGRESO = "Radio Actual (En progreso)"


class DialogoExportar(QDialog):
    """Elige qué exportar: un radio, o todos los terminados de una vez.

    Tras `exec()`, `accion` vale "uno" o "todo"; con "uno", `seleccion` es
    el radio elegido, y con "todo", `formato` es la clave del formato.
    """

    def __init__(self, opciones: list[str], n_terminados: int,
                 hay_en_progreso: bool, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Exportar")
        self.setMinimumWidth(420)
        self.accion: str | None = None
        self.seleccion: str | None = None
        self.formato: str = FORMATOS_TODO[0][1]

        lay = QVBoxLayout(self)

        # ── Un radio ──────────────────────────────────────────────────
        g_uno = QGroupBox("Un radio")
        l_uno = QVBoxLayout(g_uno)
        l_uno.addWidget(QLabel("Seleccione el radio a exportar:"))
        self._lista = QListWidget()
        self._lista.addItems(opciones)
        if opciones:
            self._lista.setCurrentRow(0)
        self._lista.itemDoubleClicked.connect(lambda _it: self._uno())
        l_uno.addWidget(self._lista)
        fila_uno = QHBoxLayout()
        fila_uno.addStretch()
        self._btn_uno = QPushButton("💾 Exportar seleccionado…")
        self._btn_uno.setToolTip(
            "Elige el formato y el nombre del archivo, como hasta ahora.")
        self._btn_uno.clicked.connect(self._uno)
        self._btn_uno.setEnabled(bool(opciones))
        fila_uno.addWidget(self._btn_uno)
        l_uno.addLayout(fila_uno)
        lay.addWidget(g_uno)

        # ── Todos ─────────────────────────────────────────────────────
        g_todo = QGroupBox("Todos los radios terminados")
        l_todo = QVBoxLayout(g_todo)
        form = QFormLayout()
        self._combo_fmt = QComboBox()
        for texto, clave, _ext in FORMATOS_TODO:
            self._combo_fmt.addItem(texto, clave)
        form.addRow("Formato:", self._combo_fmt)
        l_todo.addLayout(form)

        if n_terminados:
            texto = (f"Se crea un archivo por radio ({n_terminados} en total) "
                     "en la carpeta que elijas, con el nombre que le diste a "
                     "cada uno al terminarlo.")
        else:
            texto = "Todavía no hay radios terminados en esta imagen."
        if hay_en_progreso:
            texto += (" El radio en progreso no entra: termínalo para "
                      "exportarlo con los demás.")
        nota = QLabel(texto)
        nota.setWordWrap(True)
        nota.setStyleSheet(f"color: {SECUNDARIO_QSS};")
        l_todo.addWidget(nota)

        fila_todo = QHBoxLayout()
        fila_todo.addStretch()
        self._btn_todo = QPushButton("📦 Exportar todo…")
        self._btn_todo.setToolTip(
            "Exporta cada radio terminado a su propio archivo.")
        self._btn_todo.setEnabled(n_terminados > 0)
        self._btn_todo.clicked.connect(self._todo)
        fila_todo.addWidget(self._btn_todo)
        l_todo.addLayout(fila_todo)
        lay.addWidget(g_todo)

        # ── Cancelar ──────────────────────────────────────────────────
        fila = QHBoxLayout()
        fila.addStretch()
        btn_cancelar = QPushButton("Cancelar")
        btn_cancelar.clicked.connect(self.reject)
        fila.addWidget(btn_cancelar)
        lay.addLayout(fila)

    def _uno(self):
        item = self._lista.currentItem()
        if item is None:
            return
        self.accion = "uno"
        self.seleccion = item.text()
        self.accept()

    def _todo(self):
        self.accion = "todo"
        self.formato = self._combo_fmt.currentData()
        self.accept()


def nombre_de_archivo(nombre: str) -> str:
    """Nombre de radio apto para archivo: cambia por «_» los caracteres que
    Windows o Linux no aceptan en un nombre."""
    limpio = "".join("_" if c in '\\/:*?"<>|' or ord(c) < 32 else c
                     for c in nombre).strip().strip(".")
    return limpio or "radio"


def extension_de(clave: str) -> str:
    for _texto, k, ext in FORMATOS_TODO:
        if k == clave:
            return ext
    raise ValueError(clave)
