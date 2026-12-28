"""
dialogo_historial.py — Ventana del historial de cambios de la co-datación.

Muestra los eventos de `modulo_historial.Historial` en una tabla, con los
parámetros del evento elegido debajo, y exporta a CSV o a JSON completo.
"""

from __future__ import annotations

import os

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout,
    QHeaderView, QLabel, QMessageBox, QPushButton, QSplitter, QTableWidget,
    QTableWidgetItem, QTextBrowser, QVBoxLayout,
)

import modulo_historial as _hist
import modulo_interfaz as _ui
from estilos import color_secundario

_COLUMNAS = ("n", "Hora", "Serie", "Operación", "Qué se hizo", "Desde",
             "Años antes", "Años después", "Anillos")

_TODAS = "Todas las series"


def _esc(t) -> str:
    return (str(t).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;"))


class DialogoHistorial(QDialog):
    """Tabla del historial con filtro por serie y exportación."""

    def __init__(self, historial, series_actuales: dict, parent=None,
                 carpeta_inicial: str = "", serie_inicial: str | None = None,
                 al_exportar=None):
        super().__init__(parent)
        _ui.textos_enteros(self)
        self.setWindowTitle("Historial de cambios de la co-datación")
        self.resize(980, 600)
        self._h = historial
        self._actuales = series_actuales
        self._carpeta = carpeta_inicial or os.path.expanduser("~")
        self._al_exportar = al_exportar
        self._filas: list[dict] = []

        lay = QVBoxLayout(self)
        info = QLabel(
            f"<span style='color:{color_secundario()}; font-size:11px;'>"
            "Cada carga y cada cambio a una serie en esta sesión, con lo que "
            "lo produjo. La <b>huella</b> es un resumen de años y valores: "
            "si el «antes» de un cambio no calza con el «después» del "
            "anterior, aparece un <b>cambio sin registrar</b>. La "
            "exportación JSON guarda además cada serie como se cargó y como "
            "está ahora.</span>")
        info.setWordWrap(True)
        lay.addWidget(info)

        fila = QHBoxLayout()
        fila.addWidget(QLabel("Serie:"))
        self.combo = QComboBox()
        self.combo.addItem(_TODAS)
        nombres = []
        for e in self._h.eventos():
            if e["serie"] not in nombres:
                nombres.append(e["serie"])
        for n in sorted(nombres, key=str.lower):
            self.combo.addItem(n)
        if serie_inicial and serie_inicial in nombres:
            self.combo.setCurrentText(serie_inicial)
        self.combo.currentIndexChanged.connect(self._poblar)
        fila.addWidget(self.combo, 1)
        # Con todas las series, las cargas tapan los cambios (una fila por
        # serie del archivo); con una serie sola se ve de dónde salió.
        self.chk_cargas = QCheckBox("Mostrar cargas")
        self.chk_cargas.setChecked(self.combo.currentText() != _TODAS)
        # La casilla por omisión no se ve en el tema oscuro: el mismo estilo
        # que las del modo COFECHA.
        self.chk_cargas.setStyleSheet(
            "QCheckBox::indicator{width:14px; height:14px; border:2px solid #888;"
            " border-radius:2px; background:transparent;}"
            "QCheckBox::indicator:hover{border:2px solid #FF8C00;}"
            "QCheckBox::indicator:checked{border:2px solid #FF8C00;"
            " background:#FF8C00;}")
        self.chk_cargas.toggled.connect(self._poblar)
        fila.addWidget(self.chk_cargas)
        lay.addLayout(fila)

        split = QSplitter(Qt.Orientation.Vertical)
        self.tabla = QTableWidget(0, len(_COLUMNAS))
        self.tabla.setHorizontalHeaderLabels(_COLUMNAS)
        self.tabla.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabla.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tabla.verticalHeader().setVisible(False)
        cab = self.tabla.horizontalHeader()
        cab.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        cab.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.tabla.itemSelectionChanged.connect(self._mostrar_detalle)
        split.addWidget(self.tabla)
        self.detalle = QTextBrowser()
        self.detalle.setOpenLinks(False)
        split.addWidget(self.detalle)
        split.setSizes([400, 160])
        lay.addWidget(split, 1)

        ruta = self._h.ruta_sesion
        self.lbl_archivo = QLabel(
            f"<span style='color:{color_secundario()}; font-size:10px;'>"
            + (f"Archivo de la sesión: {_esc(ruta)}" if ruta else
               "Aún no hay eventos guardados en el archivo de la sesión.")
            + "</span>")
        self.lbl_archivo.setWordWrap(True)
        self.lbl_archivo.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.lbl_archivo)

        botones = QHBoxLayout()
        b_csv = QPushButton("💾 Exportar CSV…")
        b_csv.setToolTip("Tabla legible de los eventos que se ven (filtro incluido).")
        b_csv.clicked.connect(self._exportar_csv)
        botones.addWidget(b_csv)
        b_json = QPushButton("💾 Exportar JSON completo…")
        b_json.setToolTip(
            "Versiones de DPI y librerías, todos los eventos con sus "
            "parámetros, y cada serie como se cargó y como está ahora.")
        b_json.clicked.connect(self._exportar_json)
        botones.addWidget(b_json)
        b_carpeta = QPushButton("📂 Carpeta de sesiones")
        b_carpeta.setToolTip(
            "Abre la carpeta donde DPI guarda el historial de cada sesión.\n"
            "Esos archivos se pueden borrar sin problema.")
        b_carpeta.clicked.connect(self._abrir_carpeta)
        botones.addWidget(b_carpeta)
        botones.addStretch()
        b_cerrar = QPushButton("Cerrar")
        b_cerrar.clicked.connect(self.accept)
        botones.addWidget(b_cerrar)
        lay.addLayout(botones)

        self._poblar()

    # ── Tabla ──────────────────────────────────────────────────────────

    def _series_filtro(self):
        t = self.combo.currentText()
        return None if t == _TODAS else [t]

    def _poblar(self, *_):
        filas = self._h.filas(self._series_filtro())
        if not self.chk_cargas.isChecked():
            filas = [f for f in filas if f["operacion"] not in ("cargar", "generar")]
        self._filas = filas
        self.tabla.setRowCount(len(filas))
        for i, e in enumerate(filas):
            a = e.get("antes") or {}
            d = e.get("despues") or {}
            na, nd = a.get("n"), d.get("n")
            if na is not None and nd is not None and na != nd:
                anillos = f"{na} → {nd} ({nd - na:+d})"
            else:
                anillos = str(nd if nd is not None else (na if na is not None else ""))
            n = str(e["n"]) if "hasta" not in e else f"{e['n']}–{e['hasta']}"
            hora = e["fecha"][11:19] if len(e["fecha"]) >= 19 else e["fecha"]
            valores = [n, hora, e["serie"],
                       _hist.OPERACIONES.get(e["operacion"], e["operacion"]),
                       e["descripcion"], e["origen"],
                       _hist._texto_rango(a.get("rango")),
                       _hist._texto_rango(d.get("rango")), anillos]
            for j, v in enumerate(valores):
                it = QTableWidgetItem(v)
                if e["operacion"] == "sin_registrar":
                    it.setForeground(Qt.GlobalColor.red)
                self.tabla.setItem(i, j, it)
        if filas:
            self.tabla.selectRow(len(filas) - 1)
        else:
            self.detalle.setHtml(
                f"<span style='color:{color_secundario()};'>Sin eventos.</span>")

    def _mostrar_detalle(self):
        fila = self.tabla.currentRow()
        if fila < 0 or fila >= len(self._filas):
            return
        e = self._filas[fila]
        partes = [f"<b>{_esc(e['serie'])}</b> — {_esc(e['descripcion'])}<br>"
                  f"<span style='color:{color_secundario()};'>{_esc(e['fecha'])}"
                  f" · desde {_esc(e['origen'])}</span>"]
        p = e.get("parametros") or {}
        if p:
            filas = "".join(
                f"<tr><td style='padding-right:12px;'>{_esc(k)}</td>"
                f"<td>{_esc(_hist._texto_parametros({k: v}).split('=', 1)[1])}</td></tr>"
                for k, v in p.items())
            partes.append(f"<table style='margin-top:6px;'>{filas}</table>")
        a, d = e.get("antes"), e.get("despues")
        if a or d:
            partes.append(
                "<p style='margin-top:6px;'>Huella: "
                f"{_esc((a or {}).get('huella', '—'))} → "
                f"{_esc((d or {}).get('huella', '—'))}</p>")
        self.detalle.setHtml("".join(partes))

    # ── Exportación ────────────────────────────────────────────────────

    def _nombre_base(self) -> str:
        t = self.combo.currentText()
        base = "historial" if t == _TODAS else f"historial_{t}"
        return "".join(c if c.isalnum() or c in "._-" else "_" for c in base)

    def _elegir(self, titulo, ext, filtro) -> str | None:
        ruta, _ = QFileDialog.getSaveFileName(
            self, titulo, os.path.join(self._carpeta, self._nombre_base() + ext),
            filtro)
        if not ruta:
            return None
        if not ruta.lower().endswith(ext):
            ruta += ext
        self._carpeta = os.path.dirname(ruta)
        if self._al_exportar is not None:
            self._al_exportar(ruta)
        return ruta

    def _exportar_csv(self):
        ruta = self._elegir("Exportar historial (CSV)", ".csv", "CSV (*.csv)")
        if not ruta:
            return
        try:
            n = self._h.exportar_csv(ruta, self._series_filtro())
        except OSError as exc:
            QMessageBox.critical(self, "Error", f"No se pudo guardar:\n{exc}")
            return
        QMessageBox.information(self, "Historial exportado",
                                f"{n} fila(s) guardadas en:\n{ruta}")

    def _exportar_json(self):
        ruta = self._elegir("Exportar historial completo (JSON)", ".json",
                            "JSON (*.json)")
        if not ruta:
            return
        try:
            self._h.exportar_json(ruta, self._actuales, self._series_filtro())
        except OSError as exc:
            QMessageBox.critical(self, "Error", f"No se pudo guardar:\n{exc}")
            return
        QMessageBox.information(self, "Historial exportado",
                                f"Historial completo guardado en:\n{ruta}")

    def _abrir_carpeta(self):
        carpeta = self._h.carpeta
        try:
            os.makedirs(carpeta, exist_ok=True)
        except OSError:
            pass
        QDesktopServices.openUrl(QUrl.fromLocalFile(carpeta))
