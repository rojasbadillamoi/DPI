# -*- coding: utf-8 -*-
"""Ventana para entrenar la autodetección de una especie con radios ya medidos.

A la izquierda se eligen la especie, las imágenes medidas y sus radios, y el
ancho de la franja. A la derecha se ve la imagen con la franja verde encima
de cada radio: eso es lo que DPI va a leer. `▶ Comenzar` lee la franja en
cada filtro, aprende cómo se ve un límite en esa especie y prueba cuántos de
los límites marcados encuentra. El resultado queda en una tabla (un filtro
por renglón), en un gráfico de la firma del límite, y sobre la imagen: verde
lo que encontró, rojo lo que se le pasó, naranjo lo que inventó.

El cálculo está en modulo_entrenamiento; aquí solo hay interfaz.
"""
from __future__ import annotations

import math
import os
import threading

import numpy as np
import pyqtgraph as pg
from PyQt6.QtCore import QObject, QPointF, QThread, Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QImage, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import (
    QAbstractItemView, QComboBox, QDialog, QFileDialog, QGraphicsEllipseItem,
    QGraphicsItem, QGraphicsPathItem, QGraphicsPixmapItem, QGraphicsScene,
    QGraphicsView, QGroupBox, QHBoxLayout, QHeaderView, QInputDialog, QLabel,
    QMessageBox, QProgressBar, QPushButton, QScrollArea, QSpinBox, QSplitter,
    QTableWidget, QTableWidgetItem, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
    QWidget,
)

import estilos_graficos as _gr
import modulo_entrenamiento as me
import modulo_interfaz as _ui
from estilos import color_secundario

MAX_PIXELES_VISTA = 40e6     # imágenes más grandes se muestran reducidas
_VERDE = QColor(0, 255, 136)
_COLOR_ACIERTO = QColor("#2ecc71")
_COLOR_PERDIDO = QColor("#ff4d4d")
_COLOR_FALSO = QColor("#ffa500")

_ESTILO_CHK = (
    "QTreeWidget::indicator{width:13px; height:13px; border:2px solid #888;"
    " border-radius:2px; background:transparent;}"
    "QTreeWidget::indicator:checked{border:2px solid #FF8C00; background:#FF8C00;}"
    "QTreeWidget::indicator:indeterminate{border:2px solid #FF8C00;"
    " background:qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #FF8C00,"
    " stop:0.5 #FF8C00, stop:0.51 transparent, stop:1 transparent);}")


def _nota(texto: str) -> QLabel:
    lbl = QLabel(f"<span style='color:{color_secundario()}; font-size:10px;'>{texto}</span>")
    lbl.setWordWrap(True)
    return lbl


def _mil(n) -> str:
    return f"{int(n):,}".replace(",", " ")


def _pct(x) -> str:
    return f"{100 * x:.0f} %"


# =============================================================================
# Vista de la imagen
# =============================================================================

class _Vista(QGraphicsView):
    """Zoom con la rueda (parejo con el touchpad) y arrastre para moverse."""

    def __init__(self, escena):
        super().__init__(escena)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)

    def wheelEvent(self, ev):
        from modulo_interfaz import factor_zoom_rueda
        f = factor_zoom_rueda(ev, por_clic=1.2)
        if f is not None:
            self.scale(f, f)
        ev.accept()


# =============================================================================
# Trabajo en segundo plano
# =============================================================================

def _contar_siempre(img, radios, ppm, perfil) -> np.ndarray:
    """Aciertos, falsos y no encontrados de la autodetección de siempre (la
    búsqueda de valles, con el perfil de la especie) a lo largo de los mismos
    radios: para saber si lo aprendido de verdad la mejora."""
    import modulo_autodeteccion as ma
    canal = {"gray": "gris", "red": "rojo", "green": "verde",
             "blue": "azul"}.get(perfil.get("canal", "gray"), "gris")
    acc = np.zeros(3)
    for pz in me.piezas_de_imagen(img, radios, ppm, int(perfil.get("banda_px", 5)),
                                  canales=[canal]):
        p = pz["perfiles"][canal]
        det = np.asarray(ma.detectar_limites(np.arange(len(p), dtype=float), p, perfil), float)
        lim, h = pz["limites"], 3
        det = det[(det > h) & (det < len(p) - h)]
        m = (lim > h) & (lim < len(p) - h)
        acc += me.emparejar(det, lim[m], me.tolerancias(lim, ppm)[m])[:3]
    return acc


def _medidas_en_carpeta(ruta: str, excluir) -> list[dict]:
    """Las otras imágenes de la carpeta que ya tienen radios medidos, en DPI
    o en CooRecorder (sus .pos al lado)."""
    carpeta = os.path.dirname(os.path.abspath(ruta))
    try:
        nombres = sorted(os.listdir(carpeta))
    except OSError:
        return []
    excluir = {os.path.abspath(e) for e in excluir}
    candidatas = set(me.imagenes_con_pos(carpeta))
    for n in nombres[:5000]:
        if n.startswith(".") and n.endswith("_dpi.json"):
            candidatas.add(os.path.join(carpeta, n[1:-len("_dpi.json")]))
    out = []
    for img in sorted(candidatas):
        if img in excluir or not os.path.isfile(img):
            continue
        try:
            m = me.medidas_de_imagen(img)
        except Exception:
            continue
        if m:
            out.append(dict(ruta=img, radios=m[0], ppm=m[1], fuente=m[2]))
    return out


class _Trabajo(QObject):
    progreso = pyqtSignal(float, str)
    listo = pyqtSignal(object)
    fallo = pyqtSignal(str)

    def __init__(self, tareas, banda, cancelar: threading.Event, perfil_siempre=None):
        super().__init__()
        self._tareas = tareas
        self._banda = banda
        self._cancelar = cancelar
        self._perfil_siempre = perfil_siempre

    def run(self):
        try:
            piezas = []
            siempre = np.zeros(3)
            n = len(self._tareas)
            for i, t in enumerate(self._tareas):
                if self._cancelar.is_set():
                    raise me.Cancelado()
                self.progreso.emit(0.25 * i / n, f"Leyendo {os.path.basename(t['ruta'])}…")
                img = t["img"] if t["img"] is not None else me.leer_imagen(t["ruta"])
                if img is None:
                    raise RuntimeError(f"No se pudo abrir {t['ruta']}")
                piezas += me.piezas_de_imagen(img, t["radios"], t["ppm"], self._banda,
                                              imagen=t["ruta"])
                if self._perfil_siempre is not None:
                    siempre += _contar_siempre(img, t["radios"], t["ppm"], self._perfil_siempre)
                del img
            res = me.entrenar(
                piezas, self._banda,
                progreso=lambda f, txt: self.progreso.emit(0.25 + 0.75 * f, txt),
                cancelado=self._cancelar.is_set)
            if self._perfil_siempre is not None:
                res["siempre"] = siempre
            self.listo.emit(res)
        except me.Cancelado:
            self.fallo.emit("")
        except Exception as exc:          # se muestra en el diálogo
            self.fallo.emit(str(exc))


# =============================================================================
# Diálogo
# =============================================================================

class DialogoEntrenar(QDialog):
    """Al aceptar, `especie` y `modelo` traen lo que hay que guardar."""

    def __init__(self, especies: list[str], especie: str, actual: dict | None,
                 banda: int = 20, perfiles: dict | None = None, parent=None):
        super().__init__(parent)
        _ui.textos_enteros(self)
        self.setWindowTitle("Entrenar la autodetección con radios ya medidos")
        self.resize(1360, 880)
        self.especie: str = especie
        self.modelo: dict | None = None
        self._perfiles = perfiles or {}
        self._imagenes: list[dict] = []
        self._mostrada: int | None = None
        self._f_vista = 1.0
        self._res = None
        self._validadas = None
        self._hilo = None
        self._trabajo = None
        self._cancelar = threading.Event()
        self._items_marcas: list = []

        # ── Imagen ────────────────────────────────────────────────────
        self._escena = QGraphicsScene(self)
        self._vista = _Vista(self._escena)
        self._item_img = QGraphicsPixmapItem()
        self._item_img.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        self._escena.addItem(self._item_img)
        self._item_franja = QGraphicsPathItem()
        self._item_franja.setZValue(2)
        self._escena.addItem(self._item_franja)
        self._item_franja_off = QGraphicsPathItem()
        self._item_franja_off.setZValue(1)
        self._escena.addItem(self._item_franja_off)
        self._item_saltos = QGraphicsPathItem()
        self._item_saltos.setZValue(3)
        self._escena.addItem(self._item_saltos)
        self._item_limites = QGraphicsPathItem()
        self._item_limites.setZValue(4)
        self._escena.addItem(self._item_limites)
        self._lbl_vista = _nota(
            "La <b>franja verde</b> es lo que DPI va a leer en cada radio marcado; "
            "las rayas blancas son tus límites. Los saltos y grietas (gris) no se "
            "leen. Rueda: zoom · arrastrar: moverse.")

        # ── Especie ───────────────────────────────────────────────────
        g_esp = QGroupBox("Especie que aprende")
        l_esp = QVBoxLayout(g_esp)
        fila = QHBoxLayout()
        self._combo = QComboBox()
        self._combo.addItems(especies)
        if especie in especies:
            self._combo.setCurrentText(especie)
        self._combo.currentTextChanged.connect(self._cambio_especie)
        btn_nueva = QPushButton("＋")
        btn_nueva.setFixedWidth(30)
        btn_nueva.setToolTip("Crear una especie nueva para lo que se aprenda")
        btn_nueva.clicked.connect(self._nueva_especie)
        fila.addWidget(self._combo, 1)
        fila.addWidget(btn_nueva)
        l_esp.addLayout(fila)
        self._lbl_especie = _nota("")
        l_esp.addWidget(self._lbl_especie)

        # ── Radios ────────────────────────────────────────────────────
        g_rad = QGroupBox("Radios medidos")
        l_rad = QVBoxLayout(g_rad)
        self._arbol = QTreeWidget()
        self._arbol.setHeaderHidden(True)
        self._arbol.setStyleSheet(_ESTILO_CHK)
        self._arbol.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._arbol.itemChanged.connect(self._cambio_marcas)
        self._arbol.currentItemChanged.connect(self._cambio_actual)
        l_rad.addWidget(self._arbol, 1)
        fila = QHBoxLayout()
        btn_agregar = QPushButton("＋ Agregar imágenes medidas…")
        btn_agregar.setToolTip(
            "Otras imágenes de la misma especie ya medidas en DPI o en\n"
            "CooRecorder (sus .pos al lado de la imagen).\n"
            "Entre más imágenes, mejor aprende y más honesto es el puntaje.")
        btn_agregar.clicked.connect(self._agregar_imagenes)
        self._btn_quitar = QPushButton("Quitar")
        self._btn_quitar.setToolTip("Sacar de la lista la imagen seleccionada")
        self._btn_quitar.clicked.connect(self._quitar_imagen)
        fila.addWidget(btn_agregar, 1)
        fila.addWidget(self._btn_quitar)
        l_rad.addLayout(fila)
        self._en_carpeta: list[dict] = []
        self._btn_carpeta = QPushButton("")
        self._btn_carpeta.setToolTip(
            "Agrega de una vez las otras imágenes de la misma carpeta que ya\n"
            "tienen radios medidos en DPI o en CooRecorder (.pos). Úsalo solo si\n"
            "son de la misma especie y del mismo tipo de muestra: lo aprendido\n"
            "en una especie puede andar peor que el método de siempre en otra.")
        self._btn_carpeta.clicked.connect(self._agregar_carpeta)
        self._btn_carpeta.hide()
        l_rad.addWidget(self._btn_carpeta)
        l_rad.addWidget(_nota(
            "Cuentan los límites de anillo. Los saltos, las grietas y los límites "
            "EW/LW no son límites de anillo y no se usan."))

        # ── Franja ────────────────────────────────────────────────────
        g_fr = QGroupBox("Franja que se lee")
        l_fr = QVBoxLayout(g_fr)
        fila = QHBoxLayout()
        fila.addWidget(QLabel("Ancho:"))
        self._spin = QSpinBox()
        self._spin.setRange(1, 201)
        self._spin.setSingleStep(2)
        self._spin.setSuffix(" px")
        self._spin.setValue(2 * int(banda) + 1)
        self._spin.setToolTip(
            "Ancho total de la franja. A lo ancho se promedia, como en la\n"
            "autodetección: más ancha borra la textura de la madera; demasiado\n"
            "ancha mezcla anillos que no corren paralelos a ella.")
        self._spin.valueChanged.connect(self._cambio_banda)
        self._lbl_mm = QLabel("")
        fila.addWidget(self._spin)
        fila.addWidget(self._lbl_mm, 1)
        l_fr.addLayout(fila)
        l_fr.addWidget(_nota(
            "Lo que aprenda se usará después con esta misma franja. En las "
            "pruebas con imágenes a 2400 dpi anduvieron bien entre 21 y 61 px."))
        # Las marcas de lápiz grafito en los límites (rayas grises o
        # azuladas) cambian el color justo donde está cada límite: si la
        # franja las toca, lo aprendido puede ser la raya y no el anillo.
        self._lbl_lapiz = QLabel(
            "<span style='color:#FF8C00; font-size:10px;'>✏️ <b>Marcas de lápiz:</b> "
            "si marcaste los límites con lápiz y la franja verde pasa sobre las "
            "marcas, DPI puede aprender las rayas de lápiz en vez del anillo, y "
            "fallar después en madera sin marcar. Mira en la imagen que la franja "
            "no las toque; si las toca, angosta la franja o usa radios medidos al "
            "lado de las marcas.</span>")
        self._lbl_lapiz.setWordWrap(True)
        l_fr.addWidget(self._lbl_lapiz)

        # ── Comenzar ──────────────────────────────────────────────────
        self._lbl_resumen = QLabel("")
        self._lbl_resumen.setWordWrap(True)
        self._btn_comenzar = QPushButton("▶ Comenzar")
        self._btn_comenzar.setMinimumHeight(36)
        self._btn_comenzar.setStyleSheet(
            "QPushButton{background-color:#5cb85c; color:white; font-weight:bold;"
            " font-size:14px;} QPushButton:disabled{background-color:#777;}")
        self._btn_comenzar.setToolTip(
            "Lee la franja en cada filtro, aprende cómo se ve un límite y\n"
            "prueba cuántos de tus límites encuentra.")
        self._btn_comenzar.clicked.connect(self._comenzar)
        self._barra = QProgressBar()
        self._barra.setRange(0, 1000)
        self._barra.setTextVisible(False)
        self._barra.hide()
        self._lbl_prog = _nota("")
        self._lbl_prog.hide()
        self._btn_cancelar = QPushButton("Cancelar")
        self._btn_cancelar.clicked.connect(self._cancelar_trabajo)
        self._btn_cancelar.hide()

        izq = QWidget()
        l_izq = QVBoxLayout(izq)
        l_izq.addWidget(g_esp)
        l_izq.addWidget(g_rad, 1)
        l_izq.addWidget(g_fr)
        l_izq.addWidget(self._lbl_resumen)
        l_izq.addWidget(self._btn_comenzar)
        l_izq.addWidget(self._barra)
        l_izq.addWidget(self._lbl_prog)
        l_izq.addWidget(self._btn_cancelar)
        scroll = QScrollArea()
        scroll.setWidget(izq)
        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(330)

        # ── Resultados ────────────────────────────────────────────────
        self._panel_res = QWidget()
        l_res = QVBoxLayout(self._panel_res)
        l_res.setContentsMargins(0, 0, 0, 0)
        self._lbl_res = QLabel("")
        self._lbl_res.setWordWrap(True)
        self._lbl_res.setTextFormat(Qt.TextFormat.RichText)
        l_res.addWidget(self._lbl_res)
        fila_res = QHBoxLayout()
        self._tabla = QTableWidget(0, 6)
        self._tabla.setHorizontalHeaderLabels(
            ["Filtro", "Acierto (F1)", "Encontrados", "Inventados", "Error", "Firma"])
        self._tabla.verticalHeader().setVisible(False)
        self._tabla.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._tabla.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._tabla.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._tabla.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for c in range(1, 6):
            self._tabla.horizontalHeader().setSectionResizeMode(
                c, QHeaderView.ResizeMode.ResizeToContents)
        self._tabla.setToolTip(
            "Acierto (F1): de 0 a 1, junta lo encontrado y lo inventado.\n"
            "Se mide en cada imagen con lo aprendido solo de las otras, como\n"
            "pasaría con una imagen nueva.\n"
            "Orden: primero el que conviene guardar, el que mejor anduvo con\n"
            "todas las imágenes juntas. Elegir así acertó más en imágenes\n"
            "nuevas, aunque a veces otro renglón muestre un acierto un poco\n"
            "más alto.\n"
            "Encontrados: de tus límites, cuántos marcó.\n"
            "Inventados: de lo que marcó, cuánto no era un límite tuyo.\n"
            "Error: distancia media entre su límite y el tuyo, cuando acierta.\n"
            "Firma: cuánto mira a cada lado del límite.\n"
            "Elige otro renglón para ver ese filtro y guardarlo en su lugar.")
        self._tabla.itemSelectionChanged.connect(self._cambio_renglon)
        fila_res.addWidget(self._tabla, 3)
        self._plot = pg.PlotWidget()
        _gr.aplicar_a_pyqtgraph(self._plot)
        self._plot.setLabel("bottom", "mm desde tu límite  (← médula · corteza →)")
        # Sin el «×0.001» que pyqtgraph pone solo con valores chicos
        self._plot.getAxis("bottom").enableAutoSIPrefix(False)
        self._plot.getAxis("left").enableAutoSIPrefix(False)
        self._plot.setLabel("left", "valor relativo")
        self._plot.setMinimumWidth(320)
        fila_res.addWidget(self._plot, 2)
        l_res.addLayout(fila_res)
        fila_btn = QHBoxLayout()
        fila_btn.addWidget(QLabel(
            "<span style='color:#2ecc71'>●</span> encontrado &nbsp; "
            "<span style='color:#ff4d4d'>○</span> no encontrado &nbsp; "
            "<span style='color:#ffa500'>✕</span> inventado"))
        fila_btn.addStretch(1)
        self._btn_guardar = QPushButton("💾 Guardar")
        self._btn_guardar.setMinimumHeight(32)
        self._btn_guardar.setStyleSheet(
            "QPushButton{background-color:#FF8C00; color:white; font-weight:bold;}")
        self._btn_guardar.clicked.connect(self._guardar)
        fila_btn.addWidget(self._btn_guardar)
        l_res.addLayout(fila_btn)
        self._panel_res.hide()

        self._tabla.verticalHeader().setDefaultSectionSize(22)
        der = QSplitter(Qt.Orientation.Vertical)
        self._split_der = der
        caja_vista = QWidget()
        l_v = QVBoxLayout(caja_vista)
        l_v.setContentsMargins(0, 0, 0, 0)
        l_v.addWidget(self._vista, 1)
        l_v.addWidget(self._lbl_vista)
        der.addWidget(caja_vista)
        der.addWidget(self._panel_res)
        der.setStretchFactor(0, 3)
        der.setStretchFactor(1, 2)

        principal = QSplitter(Qt.Orientation.Horizontal)
        principal.addWidget(scroll)
        principal.addWidget(der)
        principal.setStretchFactor(1, 1)
        principal.setSizes([360, 1000])

        btn_cerrar = QPushButton("Cerrar")
        btn_cerrar.clicked.connect(self.reject)
        abajo = QHBoxLayout()
        abajo.addStretch(1)
        abajo.addWidget(btn_cerrar)
        lay = QVBoxLayout(self)
        lay.addWidget(principal, 1)
        lay.addLayout(abajo)

        if actual is not None:
            if not any(me.contar_limites(r) for r in actual.get("radios", [])):
                # Sin radios en DPI: puede estar medida en CooRecorder (.pos al lado).
                try:
                    m = me.medidas_de_imagen(actual["ruta"])
                except Exception:
                    m = None
                if m and m[2] == "CooRecorder":
                    actual = dict(actual, radios=m[0], ppm=m[1], fuente=m[2])
            self._agregar(actual)
            self._en_carpeta = _medidas_en_carpeta(actual["ruta"], [actual["ruta"]])
            if self._en_carpeta:
                n = len(self._en_carpeta)
                self._btn_carpeta.setText(
                    f"＋ Las otras {n} medidas de esta carpeta" if n > 1
                    else "＋ La otra medida de esta carpeta")
                self._btn_carpeta.show()
        self._cambio_especie(self._combo.currentText())
        self._actualizar_resumen()
        if self._imagenes:
            self._arbol.setCurrentItem(self._arbol.topLevelItem(0))

    # ── Datos ─────────────────────────────────────────────────────────

    def _agregar(self, datos: dict) -> bool:
        ruta = os.path.abspath(datos["ruta"])
        if any(os.path.abspath(d["ruta"]) == ruta for d in self._imagenes):
            return False
        radios = [r for r in datos["radios"] if me.contar_limites(r) > 0]
        datos = dict(datos, ruta=ruta, radios=radios)
        datos.setdefault("img", None)
        datos.setdefault("pixmap", None)
        self._imagenes.append(datos)
        self._arbol.blockSignals(True)
        rotulo = os.path.basename(ruta)
        if datos.get("fuente") == "CooRecorder":
            rotulo += " · CooRecorder"
        it = QTreeWidgetItem([rotulo])
        it.setData(0, Qt.ItemDataRole.UserRole, (len(self._imagenes) - 1, None))
        f = it.font(0)
        f.setBold(True)
        it.setFont(0, f)
        it.setToolTip(0, ruta)
        it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable
                    | Qt.ItemFlag.ItemIsAutoTristate)
        for j, r in enumerate(radios):
            n = me.contar_limites(r)
            hijo = QTreeWidgetItem([f"{r['nombre']} · {_mil(n)} límites"])
            hijo.setData(0, Qt.ItemDataRole.UserRole, (len(self._imagenes) - 1, j))
            hijo.setFlags(hijo.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            hijo.setCheckState(0, Qt.CheckState.Checked)
            it.addChild(hijo)
        if not radios:
            it.setText(0, f"{os.path.basename(ruta)} — sin radios medidos")
            it.setCheckState(0, Qt.CheckState.Unchecked)
            it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsUserCheckable)
        self._arbol.addTopLevelItem(it)
        if radios:
            it.setCheckState(0, Qt.CheckState.Checked)
        it.setExpanded(True)
        self._arbol.blockSignals(False)
        return True

    def _agregar_imagenes(self):
        rutas, _ = QFileDialog.getOpenFileNames(
            self, "Agregar imágenes ya medidas (en DPI o en CooRecorder)", "",
            "Imágenes o mediciones CooRecorder (*.jpg *.jpeg *.png *.tif *.tiff "
            "*.bmp *.pos);;Todos (*)")
        sin_medir, sin_imagen, nuevas = [], [], 0
        for ruta in rutas:
            if ruta.lower().endswith(".pos"):
                img = me.imagen_de_pos(ruta)
                if not img:
                    sin_imagen.append(os.path.basename(ruta))
                    continue
                ruta = img
            try:
                m = me.medidas_de_imagen(ruta)
            except Exception:
                m = None
            if not m:
                sin_medir.append(os.path.basename(ruta))
                continue
            nuevas += self._agregar(dict(ruta=ruta, radios=m[0], ppm=m[1], fuente=m[2]))
        if sin_medir or sin_imagen:
            txt = ""
            if sin_medir:
                txt += ("No tienen radios con anillos marcados, ni en DPI (su archivo "
                        "oculto «.nombre_dpi.json») ni en CooRecorder (un .pos al lado "
                        "que la nombre o tenga su mismo nombre):\n  " + "\n  ".join(sin_medir) + "\n\n")
            if sin_imagen:
                txt += ("No se encontró su imagen en la misma carpeta (la que nombra "
                        "el .pos, o una de igual nombre):\n  " + "\n  ".join(sin_imagen))
            QMessageBox.information(self, "Algunas imágenes no se agregaron", txt.strip())
        if nuevas:
            self._invalidar()
            self._actualizar_resumen()

    def _agregar_carpeta(self):
        nuevas = sum(self._agregar(d) for d in self._en_carpeta)
        self._btn_carpeta.hide()
        if nuevas:
            self._invalidar()
            self._actualizar_resumen()

    def _quitar_imagen(self):
        it = self._arbol.currentItem()
        if it is None:
            return
        while it.parent() is not None:
            it = it.parent()
        i = it.data(0, Qt.ItemDataRole.UserRole)[0]
        if self._imagenes[i].get("es_actual"):
            QMessageBox.information(
                self, "Quitar imagen",
                "Es la imagen abierta. Para no usarla, desmarca sus radios.")
            return
        del self._imagenes[i]
        self._arbol.blockSignals(True)
        self._arbol.takeTopLevelItem(self._arbol.indexOfTopLevelItem(it))
        # renumerar
        for k in range(self._arbol.topLevelItemCount()):
            top = self._arbol.topLevelItem(k)
            top.setData(0, Qt.ItemDataRole.UserRole, (k, None))
            for j in range(top.childCount()):
                top.child(j).setData(0, Qt.ItemDataRole.UserRole, (k, j))
        self._arbol.blockSignals(False)
        self._mostrada = None
        self._invalidar()
        self._actualizar_resumen()
        if self._arbol.topLevelItemCount():
            self._arbol.setCurrentItem(self._arbol.topLevelItem(0))
        else:
            self._item_img.setPixmap(QPixmap())
            self._dibujar_franjas()

    def _marcados(self, i: int) -> list[dict]:
        top = self._arbol.topLevelItem(i)
        out = []
        for j in range(top.childCount()):
            if top.child(j).checkState(0) == Qt.CheckState.Checked:
                out.append(self._imagenes[i]["radios"][j])
        return out

    def _banda(self) -> int:
        return (self._spin.value() - 1) // 2

    # ── Reacciones ────────────────────────────────────────────────────

    def _cambio_especie(self, nombre: str):
        self.especie = nombre
        prev = (self._perfiles.get(nombre) or {}).get("entrenado")
        if prev:
            txt = (f"Ya aprendió el {prev.get('fecha', '?')} con "
                   f"{_mil(prev.get('n_limites', 0))} límites (filtro "
                   f"{me.nombre_filtro(prev.get('canal', '?'))}). Si guardas, se reemplaza.")
        else:
            txt = "Todavía no ha aprendido nada: hoy usa la búsqueda de valles de siempre."
        self._lbl_especie.setText(
            f"<span style='color:{color_secundario()}; font-size:10px;'>{txt}</span>")
        if self._res is not None:
            self._actualizar_boton_guardar()

    def _nueva_especie(self):
        nombre, ok = QInputDialog.getText(self, "Nueva especie", "Nombre de la especie:")
        nombre = (nombre or "").strip()
        if not ok or not nombre:
            return
        if self._combo.findText(nombre) < 0:
            self._combo.addItem(nombre)
        self._combo.setCurrentText(nombre)

    def _cambio_marcas(self, *_):
        self._invalidar()
        self._actualizar_resumen()
        self._dibujar_franjas()

    def _cambio_banda(self, *_):
        self._invalidar()
        self._dibujar_franjas()
        self._actualizar_resumen()

    def _cambio_actual(self, actual, _anterior=None):
        if actual is None:
            return
        i, j = actual.data(0, Qt.ItemDataRole.UserRole)
        if i != self._mostrada:
            self._mostrar_imagen(i)
        if j is not None:
            r = self._imagenes[i]["radios"][j]
            pts = np.asarray(r["coords"], float) * self._f_vista
            if len(pts):
                x0, y0 = pts.min(axis=0)
                x1, y1 = pts.max(axis=0)
                m = 40
                self._vista.fitInView(x0 - m, y0 - m, x1 - x0 + 2 * m, y1 - y0 + 2 * m,
                                      Qt.AspectRatioMode.KeepAspectRatio)

    def _actualizar_resumen(self):
        n_lim = n_rad = n_img = 0
        for i in range(len(self._imagenes)):
            rs = self._marcados(i)
            if rs:
                n_img += 1
                n_rad += len(rs)
                n_lim += sum(me.contar_limites(r) for r in rs)
        ppm = self._ppm_mostrada()
        if ppm > 0:
            self._lbl_mm.setText(f"= {self._spin.value() / ppm:.2f} mm".replace(".", ","))
        else:
            self._lbl_mm.setText("")
        txt = (f"<b>{_mil(n_lim)} límites</b> en {n_rad} radio{'s' * (n_rad != 1)} "
               f"de {n_img} {'imagen' if n_img == 1 else 'imágenes'}.")
        if 0 < n_lim < me.MIN_LIMITES:
            txt += f"<br><span style='color:#ff4d4d'>Hacen falta al menos {me.MIN_LIMITES}.</span>"
        elif n_img == 1:
            txt += ("<br><span style='color:#ffa500; font-size:10px;'>"
                    "Con una sola imagen solo se puede probar dentro de esa imagen, y eso "
                    "no dice cómo andará en otras. Agrega otras imágenes ya medidas de "
                    "la especie.</span>")
        self._lbl_resumen.setText(txt)
        self._btn_comenzar.setEnabled(n_lim >= me.MIN_LIMITES and self._hilo is None)

    def _ppm_mostrada(self) -> float:
        if self._mostrada is not None and self._mostrada < len(self._imagenes):
            return float(self._imagenes[self._mostrada].get("ppm") or 0)
        return float(self._imagenes[0].get("ppm") or 0) if self._imagenes else 0.0

    # ── Imagen y franjas ──────────────────────────────────────────────

    def _mostrar_imagen(self, i: int):
        d = self._imagenes[i]
        pix = d.get("pixmap")
        f = 1.0
        if pix is None or pix.isNull():
            from PyQt6.QtWidgets import QApplication
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                img = d["img"] if d["img"] is not None else me.leer_imagen(d["ruta"])
            finally:
                QApplication.restoreOverrideCursor()
            if img is None:
                QMessageBox.warning(self, "No se pudo abrir", d["ruta"])
                return
            import cv2
            h, w = img.shape[:2]
            if w * h > MAX_PIXELES_VISTA:
                f = math.sqrt(MAX_PIXELES_VISTA / (w * h))
                img = cv2.resize(img, (int(w * f), int(h * f)), interpolation=cv2.INTER_AREA)
            rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
            hh, ww = rgb.shape[:2]
            pix = QPixmap.fromImage(QImage(rgb.data, ww, hh, 3 * ww,
                                           QImage.Format.Format_RGB888).copy())
            # solo se guarda la de la imagen abierta (ya estaba en memoria)
        self._f_vista = f
        self._item_img.setPixmap(pix)
        self._escena.setSceneRect(0, 0, pix.width(), pix.height())
        self._mostrada = i
        self._dibujar_franjas()
        self._dibujar_marcas()
        self._vista.fitInView(self._item_img, Qt.AspectRatioMode.KeepAspectRatio)
        self._actualizar_resumen()

    def _dibujar_franjas(self):
        on, off, saltos, lims = QPainterPath(), QPainterPath(), QPainterPath(), QPainterPath()
        i = self._mostrada
        if i is not None and i < len(self._imagenes):
            f = self._f_vista
            b = (self._banda() + 0.5) * f
            marcados = {id(r) for r in self._marcados(i)}
            for r in self._imagenes[i]["radios"]:
                destino = on if id(r) in marcados else off
                for v, lim in me.tramos_de_radio(r["coords"], r["es_salto"], r.get("dir_idx", 0)):
                    v = v * f
                    for a, c in zip(v[:-1], v[1:]):
                        dx, dy = c[0] - a[0], c[1] - a[1]
                        L = math.hypot(dx, dy)
                        if L < 1e-9:
                            continue
                        nx, ny = -dy / L * b, dx / L * b
                        quad = QPainterPath()
                        quad.moveTo(a[0] + nx, a[1] + ny)
                        quad.lineTo(c[0] + nx, c[1] + ny)
                        quad.lineTo(c[0] - nx, c[1] - ny)
                        quad.lineTo(a[0] - nx, a[1] - ny)
                        quad.closeSubpath()
                        destino.addPath(quad)
                    if id(r) in marcados:
                        # rayita a lo ancho de la franja en cada límite
                        for k in np.flatnonzero(lim):
                            p = v[k]
                            q = v[k - 1] if k > 0 else v[k + 1]
                            dx, dy = p[0] - q[0], p[1] - q[1]
                            L = math.hypot(dx, dy) or 1.0
                            nx, ny = -dy / L * b, dx / L * b
                            lims.moveTo(p[0] + nx, p[1] + ny)
                            lims.lineTo(p[0] - nx, p[1] - ny)
                # saltos y grietas: lo que no se lee
                c = np.asarray(r["coords"], float) * f
                s = list(r["es_salto"])
                for k in range(1, min(len(c), len(s))):
                    if s[k] is True or s[k] == "espacio":
                        saltos.moveTo(c[k - 1][0], c[k - 1][1])
                        saltos.lineTo(c[k][0], c[k][1])
        on.setFillRule(Qt.FillRule.WindingFill)
        off.setFillRule(Qt.FillRule.WindingFill)
        # Sin borde y con relleno de bobinado: los cuadriláteros que se
        # tocan en cada vértice se pintan como una sola franja pareja.
        # (QPainterPath.simplified() las uniría, pero con miles de anillos
        # tarda segundos.)
        self._item_franja.setPen(QPen(Qt.PenStyle.NoPen))
        self._item_franja.setBrush(QBrush(QColor(0, 255, 136, 55)))
        self._item_franja.setPath(on)
        self._item_franja_off.setPen(QPen(Qt.PenStyle.NoPen))
        self._item_franja_off.setBrush(QBrush(QColor(160, 160, 160, 45)))
        self._item_franja_off.setPath(off)
        pen_s = QPen(QColor(200, 200, 200, 200))
        pen_s.setCosmetic(True)
        pen_s.setWidthF(1.5)
        pen_s.setStyle(Qt.PenStyle.DashLine)
        self._item_saltos.setPen(pen_s)
        self._item_saltos.setPath(saltos)
        pen_l = QPen(QColor(255, 255, 255, 220))
        pen_l.setCosmetic(True)
        pen_l.setWidthF(1.2)
        self._item_limites.setPen(pen_l)
        self._item_limites.setPath(lims)

    def _dibujar_marcas(self):
        for it in self._items_marcas:
            self._escena.removeItem(it)
        self._items_marcas.clear()
        if self._res is None or self._validadas is None or self._mostrada is None:
            return
        ruta = self._imagenes[self._mostrada]["ruta"]
        f = self._f_vista
        for pz, v in zip(self._res["piezas"], self._validadas):
            if v is None or pz["imagen"] != ruta:
                continue
            for clave, color, forma in (("aciertos", _COLOR_ACIERTO, "punto"),
                                        ("perdidos", _COLOR_PERDIDO, "anillo"),
                                        ("falsos", _COLOR_FALSO, "cruz")):
                for s in v[clave]:
                    x, y = me.punto_en_pieza(pz, s)
                    self._items_marcas.append(self._marca(x * f, y * f, color, forma))

    def _marca(self, x, y, color, forma):
        if forma == "cruz":
            path = QPainterPath()
            path.moveTo(-4, -4)
            path.lineTo(4, 4)
            path.moveTo(-4, 4)
            path.lineTo(4, -4)
            it = QGraphicsPathItem(path)
            pen = QPen(color)
            pen.setWidthF(2.0)
            it.setPen(pen)
        else:
            r = 3.5 if forma == "punto" else 5.0
            it = QGraphicsEllipseItem(-r, -r, 2 * r, 2 * r)
            pen = QPen(color if forma == "anillo" else QColor("#0b3d20"))
            pen.setWidthF(2.0 if forma == "anillo" else 1.0)
            it.setPen(pen)
            it.setBrush(QBrush(color) if forma == "punto" else QBrush(Qt.BrushStyle.NoBrush))
        it.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
        it.setPos(x, y)
        it.setZValue(10)
        self._escena.addItem(it)
        return it

    # ── Entrenar ──────────────────────────────────────────────────────

    def _comenzar(self):
        tareas = []
        for i, d in enumerate(self._imagenes):
            rs = self._marcados(i)
            if rs:
                tareas.append(dict(ruta=d["ruta"], img=d.get("img"), radios=rs,
                                   ppm=float(d.get("ppm") or 0)))
        if not tareas:
            return
        self._invalidar()
        self._cancelar.clear()
        self._btn_comenzar.setEnabled(False)
        self._arbol.setEnabled(False)
        self._spin.setEnabled(False)
        self._barra.setValue(0)
        self._barra.show()
        self._lbl_prog.show()
        self._btn_cancelar.show()
        self._hilo = QThread(self)
        import modulo_autodeteccion as ma
        perfil = dict(ma.PERFIL_DEFECTO)
        perfil.update({k: v for k, v in (self._perfiles.get(self.especie) or {}).items()
                       if k in ma.PERFIL_DEFECTO})
        self._especie_siempre = self.especie
        self._trabajo = _Trabajo(tareas, self._banda(), self._cancelar, perfil)
        self._trabajo.moveToThread(self._hilo)
        self._hilo.started.connect(self._trabajo.run)
        self._trabajo.progreso.connect(self._al_progreso)
        self._trabajo.listo.connect(self._al_terminar)
        self._trabajo.fallo.connect(self._al_fallar)
        self._hilo.start()

    def _al_progreso(self, f: float, texto: str):
        self._barra.setValue(int(1000 * f))
        self._lbl_prog.setText(
            f"<span style='color:{color_secundario()}; font-size:10px;'>{texto}</span>")

    def _fin_trabajo(self):
        if self._hilo is not None:
            self._hilo.quit()
            self._hilo.wait()
        self._hilo = None
        self._trabajo = None
        self._barra.hide()
        self._lbl_prog.hide()
        self._btn_cancelar.hide()
        self._arbol.setEnabled(True)
        self._spin.setEnabled(True)
        self._actualizar_resumen()

    def _al_fallar(self, mensaje: str):
        self._fin_trabajo()
        if mensaje:
            QMessageBox.warning(self, "No se pudo entrenar", mensaje)

    def _cancelar_trabajo(self):
        self._cancelar.set()
        self._lbl_prog.setText("Cancelando…")

    def _al_terminar(self, res):
        self._fin_trabajo()
        self._res = res
        self._tabla.blockSignals(True)
        self._tabla.setRowCount(len(res["ranking"]))
        for k, r in enumerate(res["ranking"]):
            celdas = [
                me.nombre_filtro(r["canal"]),
                f"{r['f1']:.2f}".replace(".", ","),
                _pct(r["encontrados"]),
                _pct(r["falsos"]),
                ("—" if not np.isfinite(r["error_mm"])
                 else f"{1000 * r['error_mm']:.0f} µm"),
                f"±{r['semiancho_mm']:.2f} mm".replace(".", ","),
            ]
            for c, txt in enumerate(celdas):
                it = QTableWidgetItem(txt)
                if c:
                    it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if k == 0:
                    fnt = it.font()
                    fnt.setBold(True)
                    it.setFont(fnt)
                self._tabla.setItem(k, c, it)
        self._tabla.blockSignals(False)
        self._panel_res.show()
        alto = self._split_der.height()
        self._split_der.setSizes([int(alto * 0.55), int(alto * 0.45)])
        self._tabla.selectRow(0)
        self._cambio_renglon()

    def _renglon(self):
        filas = self._tabla.selectionModel().selectedRows() if self._res else []
        if not filas:
            return None
        return self._res["ranking"][filas[0].row()]

    def _cambio_renglon(self):
        r = self._renglon()
        if r is None:
            return
        res = self._res
        mejor = res["ranking"][0]
        nombre = me.nombre_filtro(r["canal"])
        juntas = (res["validacion"] == "imagen"
                  and len(res.get("pliegues") or []) < res["n_imagenes"])
        como = {"imagen": ("en cada grupo de imágenes, con lo aprendido solo de las demás"
                           if juntas else
                           "en cada imagen, con lo aprendido solo de las otras")
                          + " (firma, ancho y umbral), como si fuera una imagen nueva",
                "radio": "en cada radio, con lo aprendido de los otros (firma, "
                         "ancho y umbral), como si fuera un radio nuevo",
                "tramo": "en cada parte del radio, con lo aprendido del resto",
                "": "sobre los mismos datos con que aprendió (optimista)"}[res["validacion"]]
        probados = r["aciertos"] + r["no_encontrados"]
        if probados < res["n_limites"]:
            de_cuales = (f"de los {_mil(probados)} límites que se pudieron probar (de "
                         f"{_mil(res['n_limites'])}: los pegados a un salto, una grieta "
                         f"o un extremo no tienen la firma entera alrededor)")
        else:
            de_cuales = f"de tus {_mil(probados)} límites"
        txt = (f"Con <b>{nombre}</b> DPI encontró <b>{_pct(r['encontrados'])}</b> "
               f"{de_cuales}, y de lo que marcó <b>{_pct(r['falsos'])}</b> sobraba")
        if np.isfinite(r["error_mm"]):
            txt += f"; cuando acierta, queda a {1000 * r['error_mm']:.0f} µm del tuyo en promedio"
        txt += (f". Probado {como}. "
                f"<span style='color:{color_secundario()}'>Lo que mejor ve los límites en "
                f"esta especie: {me.nombre_filtro(mejor['canal'])}.</span>")
        esperable = res.get("f1_eligiendo_filtro", float("nan"))
        if r is mejor and np.isfinite(esperable) and mejor["f1"] - esperable >= 0.03:
            e_txt = f"{esperable:.2f}".replace(".", ",")
            m_txt = f"{mejor['f1']:.2f}".replace(".", ",")
            txt += ("<br>Ojo: este filtro quedó primero justamente por andar mejor en "
                    "estas imágenes. Contando eso, en una imagen nueva cabe esperar un "
                    f"acierto (F1) más cerca de {e_txt} que de {m_txt}.")
        # (las piezas ya vienen a una sola escala: mirar la de cada imagen usada)
        usadas = {p["imagen"] for p in res["piezas"]}
        ppms = sorted({float(d.get("ppm") or 0) for d in self._imagenes
                       if d["ruta"] in usadas and (d.get("ppm") or 0) > 0})
        if ppms and max(ppms) / min(ppms) > 2:
            txt += ("<br><span style='color:#ffa500'>Las imágenes tienen resoluciones "
                    f"muy distintas ({min(ppms):.1f} a {max(ppms):.1f} px/mm). Conviene "
                    "entrenar con imágenes de la misma resolución que las que vas a "
                    "medir.</span>")
        # Lo que se puede esperar de este renglón en una imagen nueva.
        f_r = min(r["f1"], esperable) if (r is mejor and np.isfinite(esperable)) else r["f1"]
        sm = res.get("siempre")
        f_s = None
        if sm is not None and sm[0] + sm[2] > 0:
            tp, fp, fn = sm
            f_s = me.f1(tp, fp, fn)
            txt += (f"<br>El método de siempre (los valles, con el perfil de "
                    f"«{getattr(self, '_especie_siempre', self.especie)}») en los mismos "
                    f"radios: encontró {_pct(tp / max(1, tp + fn))}, sobraba "
                    f"{_pct(fp / max(1, tp + fp))} (F1 "
                    + f"{f_s:.2f}".replace(".", ",") + ").")
        if res["n_imagenes"] == 1:
            txt += ("<br><span style='color:#ffa500'>Con una sola imagen la prueba es "
                    "dentro de esa misma imagen y no dice cómo andará en otras: en "
                    "araucaria, lo aprendido de una sola imagen acertó 0,45 en otra donde "
                    "el método de siempre acertaba 0,89. Agrega otras imágenes ya medidas "
                    "de la especie antes de guardar.</span>")
        if f_s is not None and f_r < f_s + 0.03:
            txt += ("<br><span style='color:#ffa500'>Lo aprendido con este filtro no mejora "
                    "al método de siempre en estas imágenes: no conviene guardarlo.</span>")
        elif min(mejor["f1"], esperable if np.isfinite(esperable) else 1.0) < 0.5:
            txt += ("<br><span style='color:#ffa500'>Acierta poco: los límites de esta "
                    "especie casi no se distinguen en la franja. Prueba otro ancho, "
                    "agrega imágenes, o revisa cada anillo igual que antes.</span>")
        self._lbl_res.setText(txt)
        self._validadas = me.detecciones_validadas(res, r)
        self._dibujar_marcas()
        self._dibujar_firma(r)
        self._actualizar_boton_guardar()

    def _dibujar_firma(self, r):
        self._plot.clear()
        x, w = me.ventanas_del_filtro(self._res, r)
        if len(w):
            p10, p90 = np.percentile(w, 10, axis=0), np.percentile(w, 90, axis=0)
            c1 = self._plot.plot(x, p10, pen=pg.mkPen((120, 120, 120, 90)))
            c2 = self._plot.plot(x, p90, pen=pg.mkPen((120, 120, 120, 90)))
            self._plot.addItem(pg.FillBetweenItem(c1, c2, brush=pg.mkBrush(120, 120, 120, 50)))
            self._plot.plot(x, w.mean(axis=0), pen=pg.mkPen("#3388FF", width=2.5))
        self._plot.addItem(pg.InfiniteLine(pos=0, angle=90, pen=pg.mkPen(
            "#FF8C00", width=1.5, style=Qt.PenStyle.DashLine)))
        # Corto, para que quepa: el nombre largo del filtro ya está en la tabla.
        self._plot.setTitle(f"Firma en {me.nombre_filtro(r['canal']).split(' · ')[0]} "
                            f"· {_mil(len(w))} límites", size="10pt")

    def _actualizar_boton_guardar(self):
        r = self._renglon()
        if r is None:
            return
        self._btn_guardar.setText(
            f"💾 Guardar «{me.nombre_filtro(r['canal']).split(' · ')[0]}» en «{self.especie}»")

    def _guardar(self):
        r = self._renglon()
        if r is None or not self.especie:
            return
        imagenes = sorted({p["imagen"] for p in self._res["piezas"]})
        self.modelo = me.modelo_desde_ranking(self._res, r, imagenes)
        self.accept()

    def _invalidar(self):
        """Lo calculado ya no corresponde a la selección o a la franja."""
        if self._res is None:
            return
        self._res = None
        self._validadas = None
        self._panel_res.hide()
        self._dibujar_marcas()

    def reject(self):
        if self._hilo is not None:
            self._cancelar.set()
            self._hilo.quit()
            self._hilo.wait(5000)
        super().reject()
