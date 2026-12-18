# -*- coding: utf-8 -*-
"""Ventana de excentricidad e inclinación de una rodela escaneada.

Cuatro análisis que se eligen por separado, porque responden preguntas
distintas y necesitan datos distintos:

  Forma de la rodela         el borde (lo detecta el programa); sin radios.
  Posición de la médula      el borde y la médula (de los radios o un clic).
  Forma y médula año a año   tres radios o más medidos desde la médula.
  Año de inclinación         dos radios o más (índice de Braam et al., 1987).

Lo que no se puede calcular con lo medido queda desactivado, con el motivo.
Lo que se corrige sobre la imagen queda guardado junto con ella.
"""
from __future__ import annotations

import csv
import os

import numpy as np
import pandas as pd
import pyqtgraph as pg
from PyQt6.QtCore import Qt, QPointF, QSettings, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QFont, QImage, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QGraphicsEllipseItem,
    QGraphicsItem, QGraphicsLineItem, QGraphicsPathItem, QGraphicsPixmapItem,
    QGraphicsScene, QGraphicsSimpleTextItem, QGraphicsView, QGroupBox, QHBoxLayout,
    QLabel, QMessageBox, QPushButton, QScrollArea, QSpinBox, QSplitter, QTabWidget,
    QTextBrowser, QVBoxLayout, QWidget,
)

import estilos_graficos as _gr
import modulo_excentricidad as _exc
from estilos import color_secundario

PUNTOS_BORDE = 48
LADO_VISTA = 1400      # la imagen se muestra reducida a este lado máximo
_CLAVE = "excentricidad/"

_ESTILO_CHK = (
    "QCheckBox::indicator{width:14px; height:14px; border:2px solid #888;"
    " border-radius:2px; background:transparent;}"
    "QCheckBox::indicator:checked{border:2px solid #FF8C00; background:#FF8C00;}"
    "QCheckBox::indicator:disabled{border:2px solid #555;}")

# (clave, título, qué calcula y qué necesita)
OPCIONES = [
    ("forma", "Forma de la rodela",
     "Cuánto se aparta el contorno de un círculo: excentricidad de la elipse "
     "ajustada al borde (0 = círculo), razón de ejes y diámetros máximo y "
     "mínimo. Usa solo el borde; no necesita radios."),
    ("medula", "Posición de la médula",
     "Dónde queda la médula entre el centro de la rodela y su borde: 0 = "
     "centrada, 1 = en el borde, y hacia qué lado. Usa el borde y la médula, "
     "que sale de los radios o se marca con un clic."),
    ("anual", "Forma y médula año a año",
     "Las mismas medidas con el borde de cada anillo, reconstruido con los "
     "radios: muestra desde cuándo creció excéntrica. Necesita tres radios o "
     "más medidos desde la médula (cinco para la elipse)."),
    ("inclinacion", "Año de inclinación (índice de Braam)",
     "Índice (a − b)/(a + b) año por año entre el radio ancho (a) y otro (b). "
     "Cuando el árbol se inclina, un lado empieza a crecer más que el otro y "
     "el índice sube de golpe: el programa busca ese año. Necesita dos radios "
     "medidos."),
]

AYUDA = """
<h3>Qué calcula cada análisis</h3>
<p><b>Forma de la rodela.</b> Se ajusta una elipse a los puntos del borde
(Fitzgibbon et al., 1999) y se informa su excentricidad e = √(1 − (b/a)²), que
vale 0 en un círculo y se acerca a 1 en una elipse muy alargada, y la razón
entre el eje menor y el mayor. Como una rodela lobulada no es una elipse, se
dan también el diámetro mayor y el menor medidos por el centro sobre el borde
real. El borde se separa del fondo por color y se afina con GrabCut (Rother et
al., 2004); se corrige arrastrando los puntos o se dibuja a mano.</p>
<p><b>Posición de la médula.</b> La distancia de la médula al centro de la
rodela (el centroide del contorno) dividida por la distancia del centro al
borde en esa misma dirección: 0 es una médula centrada y 1 una médula en el
borde. Se mide sobre el borde real, no sobre la elipse. Responde a «cuán
excéntrica es la muestra» aunque solo se pueda medir un radio.</p>
<p><b>Forma y médula año a año.</b> Con tres radios o más desde la médula, el
borde de cada año se reconstruye sumando los anchos medidos en cada radio, y
se calculan para ese borde las mismas medidas. Muestra cuándo empezó a correrse
la médula. Con tres o cuatro radios el borde se aproxima con un círculo; con
cinco o más, con una elipse.</p>
<p><b>Año de inclinación.</b> Un árbol inclinado forma madera de reacción y
crece más de un lado: en coníferas, pendiente abajo (madera de compresión); en
latifoliadas, pendiente arriba (madera de tensión). El índice
(a − b)/(a + b) compara año por año el radio ancho (a) con otro (b): vale 0
cuando los dos crecen igual y sube cuando a crece más. Un aumento brusco marca
el año de la inclinación (Braam et al., 1987; Tumajer y Treml, 2013).</p>
<ul>
<li><b>El ancho y uno perpendicular</b>: el original de Braam et al. (1987).
Se usa un radio a unos 90° del ancho porque en el lado estrecho los anillos
suelen ser tan finos que no se pueden medir bien.</li>
<li><b>El ancho y el opuesto</b>: una variante que usa el lado estrecho. Da un
cambio más marcado, porque ese lado además crece menos, pero exige poder
medirlo. Equivale al índice de Alestalo (1971), a/(a + b), reescalado.</li>
<li><b>Todos los pares</b>: con más radios, se prueban todos y se muestra el
de cambio más claro. Sirve cuando no se sabe hacia dónde se inclinó el árbol,
o cuando el cambio no se ve a simple vista.</li>
</ul>
<p>El año es el de mayor diferencia entre la media del índice en los N años
desde ese año y en los N anteriores (la «ventana», 10 por omisión). La
<b>p</b> dice con qué frecuencia una serie sin inclinación, con la misma
variación y persistencia de un año al siguiente, da un aumento así de grande
en algún año; considera que se buscó el máximo entre todos los años. Con
varios pares se multiplica además por el número de pares, porque elegir el
mejor es otra búsqueda. <b>p &lt; 0,05</b>: cambio claro. <b>0,05 a 0,10</b>:
posible. <b>Más de 0,10</b>: no se distingue de la variación normal.</p>
<p><b>Qué tan preciso es el año.</b> En pares simulados con el ruido de
rodelas reales y el lado ancho creciendo un 80 % más desde un año conocido, el
año detectado quedó a ±3 del verdadero en 33 de 40 con el par perpendicular,
tanto si la inclinación duraba como si se pasaba en 15 años; sin inclinación,
p &lt; 0,05 salió en 1 de 100. Con un aumento del 40 % el año se pierde la
mitad de las veces. Es una guía para ir a mirar la madera: confírmalo con la
madera de reacción en la imagen.</p>
"""


def _fmt_p(p) -> str:
    """«p < 0,01» o «p = 0,03»."""
    if p is None or not np.isfinite(p):
        return "p —"
    return "p < 0,01" if p < 0.01 else "p = " + f"{p:.2f}".replace(".", ",")


def _n(v, nd=2) -> str:
    """Número con coma decimal."""
    try:
        if not np.isfinite(v):
            return "—"
    except TypeError:
        return str(v)
    return f"{v:.{nd}f}".replace(".", ",")


def _leyenda(g):
    """Leyenda abajo a la derecha, semitransparente: arriba a la izquierda
    tapaba justo el tramo del cambio."""
    leg = g.addLegend(offset=(-10, -10), labelTextSize="8pt")
    leg.setBrush(pg.mkBrush(40, 40, 40, 150))
    return leg


def _celda(v):
    if v is None or (isinstance(v, float) and not np.isfinite(v)):
        return ""
    if isinstance(v, (float, np.floating)):
        return round(float(v), 4)
    return v


class _Manija(QGraphicsEllipseItem):
    """Punto que se arrastra y avisa cuando se movió."""

    def __init__(self, x, y, radio, color, al_mover, z=10):
        super().__init__(-radio, -radio, 2 * radio, 2 * radio)
        self.setPos(x, y)
        self.setBrush(QBrush(QColor(color)))
        self.setPen(QPen(QColor("white"), 1))
        self.setZValue(z)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges, True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
        self.setCursor(Qt.CursorShape.SizeAllCursor)
        self._al_mover = al_mover

    def itemChange(self, change, value):
        if (change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged
                and self._al_mover is not None):
            self._al_mover(self)
        return super().itemChange(change, value)


class _Vista(QGraphicsView):
    """Zoom con la rueda; un clic en la imagen (no en una manija) avisa."""
    clic = pyqtSignal(float, float)

    def __init__(self, escena):
        super().__init__(escena)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setDragMode(QGraphicsView.DragMode.NoDrag)

    def wheelEvent(self, ev):
        # Proporcional al giro: con un factor fijo por evento, el touchpad
        # de un notebook hacía un zoom desbocado.
        from modulo_interfaz import factor_zoom_rueda
        f = factor_zoom_rueda(ev, por_clic=1.15)
        if f is not None:
            self.scale(f, f)
        ev.accept()

    def mousePressEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton:
            item = self.itemAt(ev.position().toPoint())
            if not isinstance(item, _Manija):
                p = self.mapToScene(ev.position().toPoint())
                self.clic.emit(p.x(), p.y())
                return
        super().mousePressEvent(ev)


class DialogoExcentricidad(QDialog):
    def __init__(self, img_bgr, px_por_mm: float, caminos: dict | None = None,
                 estado: dict | None = None, codigo: str = "", carpeta: str = "",
                 parent=None):
        super().__init__(parent)
        self.setWindowTitle("Excentricidad e inclinación de la rodela")
        self.resize(1300, 860)
        self._img = img_bgr
        self._px_mm = float(px_por_mm) if px_por_mm else 1.0
        self._codigo = codigo or "rodela"
        self._carpeta = carpeta
        self._analisis_radios = _exc.analizar(caminos or {}, self._px_mm)
        self._radios = self._analisis_radios.get("radios", [])
        self._estado_inicial = dict(estado or {})
        self._incl = None
        self._aviso_borde = ""
        cfg = QSettings("MoiCedrus", "DPI")

        # ── Imagen reducida para mostrar ──────────────────────────────
        import cv2
        chico, self._f = _exc._reducir(img_bgr, LADO_VISTA)
        rgb = cv2.cvtColor(chico, cv2.COLOR_BGR2RGB)
        h, w = rgb.shape[:2]
        qimg = QImage(rgb.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()
        self._escena = QGraphicsScene(self)
        self._escena.addItem(QGraphicsPixmapItem(QPixmap.fromImage(qimg)))
        self._vista = _Vista(self._escena)
        self._vista.clic.connect(self._clic_en_imagen)

        self._linea_borde = QGraphicsPathItem()
        self._linea_borde.setPen(QPen(QColor("#2ecc71"), 2))
        self._linea_borde.setZValue(5)
        self._escena.addItem(self._linea_borde)
        self._linea_elipse = QGraphicsPathItem()
        pen_el = QPen(QColor("#f1c40f"), 1.5)
        pen_el.setStyle(Qt.PenStyle.DashLine)
        self._linea_elipse.setPen(pen_el)
        self._linea_elipse.setZValue(4)
        self._escena.addItem(self._linea_elipse)
        self._linea_medula = QGraphicsPathItem()
        self._linea_medula.setPen(QPen(QColor("#e74c3c"), 1.5))
        self._linea_medula.setZValue(6)
        self._escena.addItem(self._linea_medula)
        self._lineas_radios = self._dibujar_radios()

        self._manijas_borde: list[_Manija] = []
        self._borde_listo = False
        self._centro = None
        self._centro_a_mano = False
        self._medula = None
        self._medula_origen = ""
        self._marcando_medula = False
        self._marcando_borde = False
        self._puntos_a_mano: list = []
        self._marcas_a_mano: list = []

        # ── Qué calcular ──────────────────────────────────────────────
        g_opc = QGroupBox("Qué calcular")
        l_opc = QVBoxLayout(g_opc)
        self._chk = {}
        for clave, titulo, desc in OPCIONES:
            ok, motivo = self._disponible(clave)
            chk = QCheckBox(titulo)
            chk.setStyleSheet(_ESTILO_CHK)
            f = chk.font()
            f.setBold(True)
            chk.setFont(f)
            chk.setEnabled(ok)
            chk.setChecked(ok and cfg.value(_CLAVE + clave, True, type=bool))
            chk.toggled.connect(self._cambio_opciones)
            l_opc.addWidget(chk)
            texto = desc + ("" if ok else f"<br><i>No disponible: {motivo}</i>")
            lbl = QLabel(f"<span style='color:{color_secundario()}; font-size:10px;'>"
                         f"{texto}</span>")
            lbl.setWordWrap(True)
            lbl.setContentsMargins(22, 0, 0, 4)
            l_opc.addWidget(lbl)
            self._chk[clave] = chk
        btn_ayuda = QPushButton("❓ Qué calcula cada análisis y cómo se lee")
        btn_ayuda.clicked.connect(self._mostrar_ayuda)
        l_opc.addWidget(btn_ayuda)

        # ── Borde y médula ────────────────────────────────────────────
        self._g_borde = QGroupBox("Borde y médula")
        l_b = QVBoxLayout(self._g_borde)
        lbl_b = QLabel(
            f"<span style='color:{color_secundario()}; font-size:10px;'>"
            "El borde verde y el centro azul los pone el programa; arrastra los "
            "puntos si no calzan, o marca el borde a mano si la detección no "
            "sirve. La médula (rojo) sale de los radios o se marca con un clic. "
            "La rueda acerca la imagen.</span>")
        lbl_b.setWordWrap(True)
        l_b.addWidget(lbl_b)
        btn_borde = QPushButton("Detectar el borde de nuevo")
        btn_borde.clicked.connect(lambda: self._poner_borde(self._detectar_borde()))
        btn_centro = QPushButton("Centro automático")
        btn_centro.setToolTip("Vuelve a poner el centro en el centroide del contorno.")
        btn_centro.clicked.connect(self._centro_automatico)
        self._btn_medula = QPushButton("Marcar la médula")
        self._btn_medula.setCheckable(True)
        self._btn_medula.setToolTip("Activa y haz clic sobre la médula en la imagen.\n"
                                    "Después se puede arrastrar para ajustarla.")
        self._btn_medula.toggled.connect(self._alternar_marcar_medula)
        self._btn_borde_mano = QPushButton("Marcar el borde a mano")
        self._btn_borde_mano.setCheckable(True)
        self._btn_borde_mano.setToolTip(
            "Para cuando la detección no sirve: haz clic alrededor del borde,\n"
            "en orden, y vuelve a pulsar el botón para terminar (al menos 5\n"
            "puntos). Después se pueden arrastrar como los detectados.")
        self._btn_borde_mano.toggled.connect(self._alternar_borde_a_mano)
        btn_radios = QPushButton("Médula de los radios")
        btn_radios.setToolTip("Usa el punto de partida de los radios guardados.")
        btn_radios.setEnabled(bool(self._radios))
        btn_radios.clicked.connect(self._medula_de_radios)
        for a, b in ((btn_borde, self._btn_borde_mano), (btn_centro, self._btn_medula)):
            f1 = QHBoxLayout()
            f1.addWidget(a)
            f1.addWidget(b)
            l_b.addLayout(f1)
        l_b.addWidget(btn_radios)

        # ── Opciones del año de inclinación ───────────────────────────
        self._g_incl = QGroupBox("Año de inclinación")
        l_i = QFormLayout(self._g_incl)
        self._combo_modo = QComboBox()
        for k, txt in _exc.MODOS_PAR.items():
            self._combo_modo.addItem(txt, k)
        modo = cfg.value(_CLAVE + "modo_par", _exc.MODO_PAR_DEFECTO, type=str)
        i_modo = self._combo_modo.findData(modo)
        self._combo_modo.setCurrentIndex(max(i_modo, 0))
        self._combo_modo.setToolTip(
            "Qué par de radios se compara. El radio ancho es el más largo.\n"
            "Perpendicular: el original de Braam; no necesita el lado estrecho.\n"
            "Opuesto: usa el lado estrecho, si se pudo medir.\n"
            "Todos: prueba cada par y muestra el de cambio más claro.")
        self._combo_modo.currentIndexChanged.connect(self._recalcular_inclinacion)
        l_i.addRow("Pares:", self._combo_modo)
        self._spin_ventana = QSpinBox()
        self._spin_ventana.setRange(3, 30)
        self._spin_ventana.setValue(cfg.value(_CLAVE + "ventana",
                                              _exc.VENTANA_INCLINACION, type=int))
        self._spin_ventana.setSuffix(" años")
        self._spin_ventana.setToolTip(
            "Años antes y después que se promedian para comparar.\n"
            "Más corta: sigue cambios breves, pero el año sale más inseguro.\n"
            "Más larga: más segura, pero un cambio que dura poco se diluye.")
        self._spin_ventana.valueChanged.connect(self._recalcular_inclinacion)
        l_i.addRow("Ventana:", self._spin_ventana)
        self._combo_par = QComboBox()
        self._combo_par.setToolTip("Los pares probados, del cambio más claro al menos claro.\n"
                                   "Elige otro para verlo en el gráfico.")
        self._combo_par.currentIndexChanged.connect(lambda _: (self._dibujar_inclinacion(),
                                                              self._resaltar_par(),
                                                              self._actualizar()))
        l_i.addRow("Par mostrado:", self._combo_par)
        # Sin esto cada combo pide el ancho de su texto más largo y el panel
        # queda más ancho que la ventana: las descripciones no se ajustan.
        for cb in (self._combo_modo, self._combo_par):
            cb.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            cb.setMinimumContentsLength(18)

        # ── Resultados y gráficos ─────────────────────────────────────
        self._lbl = QLabel()
        self._lbl.setWordWrap(True)
        self._lbl.setTextFormat(Qt.TextFormat.RichText)
        self._lbl.setAlignment(Qt.AlignmentFlag.AlignTop)
        self._lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        self._graf_incl = pg.PlotWidget(title="Índice (a − b)/(a + b) año por año")
        _leyenda(self._graf_incl)
        self._graf_incl.showGrid(x=True, y=True, alpha=0.3)
        self._graf_incl.setLabel("bottom", "Año")
        _gr.aplicar_a_pyqtgraph(self._graf_incl)
        self._graf_anual = pg.PlotWidget(title="Forma y médula año a año")
        _leyenda(self._graf_anual)
        self._graf_anual.showGrid(x=True, y=True, alpha=0.3)
        self._graf_anual.setLabel("bottom", "Año")
        _gr.aplicar_a_pyqtgraph(self._graf_anual)
        self._tabs = QTabWidget()
        self._tabs.addTab(self._graf_incl, "Año de inclinación")
        self._tabs.addTab(self._graf_anual, "Año a año")

        panel = QWidget()
        lay_p = QVBoxLayout(panel)
        g_res = QGroupBox("Resultados")
        QVBoxLayout(g_res).addWidget(self._lbl)
        lay_p.addWidget(g_opc)
        lay_p.addWidget(self._g_incl)
        lay_p.addWidget(g_res)
        lay_p.addWidget(self._g_borde)
        lay_p.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(panel)
        derecha = QSplitter(Qt.Orientation.Vertical)
        derecha.addWidget(scroll)
        derecha.addWidget(self._tabs)
        derecha.setSizes([560, 300])

        fila = QHBoxLayout()
        btn_exp = QPushButton("💾 Exportar resultados (.csv)")
        btn_exp.clicked.connect(self._exportar)
        btn_img = QPushButton("🖼 Guardar imagen")
        btn_img.clicked.connect(self._guardar_imagen)
        btn_cerrar = QPushButton("Cerrar")
        btn_cerrar.clicked.connect(self.accept)
        fila.addWidget(btn_exp)
        fila.addWidget(btn_img)
        fila.addStretch()
        fila.addWidget(btn_cerrar)

        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(self._vista)
        split.addWidget(derecha)
        split.setSizes([760, 540])
        lay = QVBoxLayout(self)
        lay.addWidget(split, 1)
        lay.addLayout(fila)

        # ── Estado inicial ────────────────────────────────────────────
        e = self._estado_inicial
        if e.get("medula"):
            self._poner_medula(*e["medula"], origen=e.get("medula_origen", "mano"))
        elif self._radios:
            self._medula_de_radios()
        self._cambio_opciones()
        self._vista.fitInView(self._escena.itemsBoundingRect(),
                              Qt.AspectRatioMode.KeepAspectRatio)

    # ------------------------------------------------------------------
    # Opciones
    # ------------------------------------------------------------------
    def _disponible(self, clave: str) -> tuple[bool, str]:
        n = len(self._radios)
        if clave == "anual":
            serie = self._analisis_radios.get("serie")
            if n < 3:
                return False, f"hay {n} radio(s) medido(s) desde la médula; hacen falta tres."
            if serie is None or serie.empty or not np.isfinite(
                    serie.get("medula_relativa", pd.Series(dtype=float))).any():
                return False, "los radios no tienen años en común."
            return True, ""
        if clave == "inclinacion" and n < 2:
            return False, f"hay {n} radio(s) medido(s); hacen falta dos."
        return True, ""

    def _activo(self, clave: str) -> bool:
        c = self._chk.get(clave)
        return bool(c is not None and c.isEnabled() and c.isChecked())

    def _cambio_opciones(self, *_):
        cfg = QSettings("MoiCedrus", "DPI")
        for k, c in self._chk.items():
            if c.isEnabled():
                cfg.setValue(_CLAVE + k, c.isChecked())
        usa_borde = self._activo("forma") or self._activo("medula")
        if usa_borde and not self._borde_listo:
            from PyQt6.QtWidgets import QApplication
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                b = self._estado_inicial.get("borde")
                self._poner_borde(np.asarray(b, float) if b else self._detectar_borde())
                if self._estado_inicial.get("centro"):
                    self._poner_centro(*self._estado_inicial["centro"], a_mano=True)
            finally:
                QApplication.restoreOverrideCursor()
        self._g_borde.setVisible(usa_borde)
        for it in [self._linea_borde, self._linea_elipse, self._linea_medula,
                   *self._manijas_borde] + ([self._centro] if self._centro else []):
            it.setVisible(usa_borde)
        if self._medula is not None:
            self._medula.setVisible(usa_borde)
        incl = self._activo("inclinacion")
        self._g_incl.setVisible(incl)
        self._tabs.setTabVisible(0, incl)
        self._tabs.setTabVisible(1, self._activo("anual"))
        self._tabs.setVisible(incl or self._activo("anual"))
        if incl and self._incl is None:
            self._recalcular_inclinacion()
        for it in self._lineas_radios:
            it.setVisible(incl or self._activo("anual") or not usa_borde)
        self._resaltar_par()
        self._dibujar_anual()
        self._actualizar()

    def _mostrar_ayuda(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("Excentricidad e inclinación: qué calcula cada análisis")
        dlg.resize(720, 640)
        tb = QTextBrowser()
        tb.setHtml(AYUDA + "<p style='font-size:10px;'>Referencias: Alestalo, J., 1971, "
                   "<i>Fennia</i> 105; Braam, R.R., Weiss, E.E.J., Burrough, P.A., "
                   "1987, <i>Catena</i> 14, 573–584; Fitzgibbon, A., Pilu, M., "
                   "Fisher, R.B., 1999, <i>IEEE TPAMI</i> 21, 476–480; Rother, C., "
                   "Kolmogorov, V., Blake, A., 2004, <i>ACM TOG</i> 23, 309–314; "
                   "Tumajer, J., Treml, V., 2013, <i>Geochronometria</i> 40, 59–76.</p>")
        b = QPushButton("Cerrar")
        b.clicked.connect(dlg.accept)
        l = QVBoxLayout(dlg)
        l.addWidget(tb)
        l.addWidget(b, alignment=Qt.AlignmentFlag.AlignRight)
        dlg.exec()

    # ------------------------------------------------------------------
    # Radios sobre la imagen
    # ------------------------------------------------------------------
    def _dibujar_radios(self):
        items = []
        esc = self._px_mm * self._f
        for r in self._radios:
            p0, p1 = r["medula"] * esc, r["corteza"] * esc
            ln = QGraphicsLineItem(p0[0], p0[1], p1[0], p1[1])
            ln.setPen(QPen(QColor(160, 160, 160, 200), 2))
            ln.setZValue(3)
            ln.setData(0, r["nombre"])
            self._escena.addItem(ln)
            tx = QGraphicsSimpleTextItem(r["nombre"])
            tx.setBrush(QBrush(QColor("white")))
            tx.setPos(p1[0], p1[1])
            tx.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
            tx.setZValue(3)
            self._escena.addItem(tx)
            items += [ln, tx]
        return items

    def _par_actual(self):
        if not self._incl or not self._incl["pares"]:
            return None
        k = self._combo_par.currentIndex()
        pares = self._incl["pares"]
        return pares[k] if 0 <= k < len(pares) else pares[0]

    def _resaltar_par(self):
        par = self._par_actual() if self._activo("inclinacion") else None
        for it in self._lineas_radios:
            if not isinstance(it, QGraphicsLineItem):
                continue
            nombre = it.data(0)
            if par and nombre == par["ancho"]:
                it.setPen(QPen(QColor("#FF8C00"), 3))
            elif par and nombre == par["otro"]:
                it.setPen(QPen(QColor("#00bcd4"), 3))
            else:
                it.setPen(QPen(QColor(160, 160, 160, 200), 2))

    # ------------------------------------------------------------------
    # Año de inclinación y serie anual
    # ------------------------------------------------------------------
    def _recalcular_inclinacion(self, *_):
        if len(self._radios) < 2:
            return
        cfg = QSettings("MoiCedrus", "DPI")
        modo = self._combo_modo.currentData()
        cfg.setValue(_CLAVE + "modo_par", modo)
        cfg.setValue(_CLAVE + "ventana", self._spin_ventana.value())
        self._incl = _exc.inclinacion(self._radios, modo, self._spin_ventana.value())
        self._combo_par.blockSignals(True)
        self._combo_par.clear()
        for f in self._incl["pares"]:
            anio = f["anio"] if f["anio"] is not None else "—"
            self._combo_par.addItem(
                f"{f['ancho']} (ancho) – {f['otro']}, {f['angulo']:.0f}° · año {anio} · "
                f"{_fmt_p(f.get('p_corregida', f['p']))}")
        self._combo_par.blockSignals(False)
        self._combo_par.setEnabled(len(self._incl["pares"]) > 1)
        self._dibujar_inclinacion()
        self._resaltar_par()
        self._actualizar()

    def _dibujar_inclinacion(self):
        g = self._graf_incl
        g.clear()
        par = self._par_actual()
        if par is None:
            return
        ind = _exc.indice_par(self._radios[par["i"]], self._radios[par["j"]])
        if ind.empty:
            return
        x = ind.index.to_numpy(dtype=float)
        g.plot(x, ind["anual"].to_numpy(dtype=float), pen=pg.mkPen("#7f8c8d", width=1),
               name=f"anual, {par['ancho']} − {par['otro']}")
        g.plot(x, ind["acumulado"].to_numpy(dtype=float),
               pen=pg.mkPen("#27ae60", width=2, style=Qt.PenStyle.DashLine),
               name="acumulado (radios hasta ese año)")
        g.addItem(pg.InfiniteLine(pos=0, angle=0, pen=pg.mkPen("#999", width=1)))
        if par["anio"] is not None:
            w = par["ventana"]
            a = par["anio"]
            g.plot([a - w, a - 0.5], [par["antes"]] * 2, pen=pg.mkPen("#3498db", width=3),
                   name=f"media de {w} años antes y después")
            g.plot([a, a + w - 1], [par["despues"]] * 2, pen=pg.mkPen("#3498db", width=3))
            g.addItem(pg.InfiniteLine(pos=a, angle=90,
                                      pen=pg.mkPen("#FF8C00", width=2,
                                                   style=Qt.PenStyle.DashLine),
                                      label=str(a), labelOpts={"position": 0.92}))

    def _dibujar_anual(self):
        g = self._graf_anual
        g.clear()
        if not self._activo("anual"):
            return
        serie = self._analisis_radios.get("serie")
        if serie is None or serie.empty:
            return
        x = serie.index.to_numpy(dtype=float)
        g.plot(x, serie["medula_relativa"].to_numpy(dtype=float),
               pen=pg.mkPen("#e74c3c", width=2), name="médula (0 centrada, 1 en el borde)")
        if np.isfinite(serie["excentricidad"]).any():
            g.plot(x, serie["excentricidad"].to_numpy(dtype=float),
                   pen=pg.mkPen("#f1c40f", width=2), name="excentricidad de la elipse")

    # ------------------------------------------------------------------
    # Elementos sobre la imagen (en px de la imagen completa)
    # ------------------------------------------------------------------
    def _detectar_borde(self):
        c = _exc.detectar_contorno(self._img)
        if c is None:
            # Sin borde reconocible: un círculo de partida para arrastrar.
            h, w = self._img.shape[:2]
            t = np.linspace(0, 2 * np.pi, PUNTOS_BORDE, endpoint=False)
            r = 0.4 * min(h, w)
            self._aviso_borde = ("No se reconoció el borde automáticamente: "
                                 "arrastra los puntos verdes hasta él.")
            return np.column_stack([w / 2 + r * np.cos(t), h / 2 + r * np.sin(t)])
        self._aviso_borde = ""
        return _exc.muestrear_contorno(c, PUNTOS_BORDE)

    def _poner_borde(self, pts):
        for m in self._manijas_borde:
            self._escena.removeItem(m)
        self._manijas_borde = [
            _Manija(x * self._f, y * self._f, 4, "#2ecc71", self._movio_algo)
            for x, y in pts]
        for m in self._manijas_borde:
            self._escena.addItem(m)
        self._borde_listo = True
        if not self._centro_a_mano:
            self._centro_automatico()
        self._actualizar()

    def _borde_px(self) -> np.ndarray:
        return np.array([[m.pos().x() / self._f, m.pos().y() / self._f]
                         for m in self._manijas_borde])

    def _poner_centro(self, x, y, a_mano):
        if self._centro is None:
            self._centro = _Manija(x * self._f, y * self._f, 6, "#3498db",
                                   self._movio_centro, z=11)
            self._escena.addItem(self._centro)
        else:
            # Sin avisar: moverlo desde acá no es una corrección del usuario.
            self._centro.setFlag(QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges, False)
            self._centro.setPos(x * self._f, y * self._f)
            self._centro.setFlag(QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges, True)
        self._centro_a_mano = a_mano

    def _centro_automatico(self):
        b = self._borde_px()
        if len(b) >= 3:
            c = _exc.centroide_poligono(b)
            self._poner_centro(c[0], c[1], a_mano=False)
            self._actualizar()

    def _poner_medula(self, x, y, origen):
        if self._medula is None:
            self._medula = _Manija(x * self._f, y * self._f, 6, "#e74c3c",
                                   self._movio_medula, z=12)
            self._escena.addItem(self._medula)
        else:
            self._medula.setFlag(QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges, False)
            self._medula.setPos(x * self._f, y * self._f)
            self._medula.setFlag(QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges, True)
        self._medula_origen = origen
        self._actualizar()

    def _medula_de_radios(self):
        m = self._analisis_radios.get("medula")
        if m is not None:
            self._poner_medula(m[0] * self._px_mm, m[1] * self._px_mm, origen="radios")

    def _alternar_marcar_medula(self, activo):
        if activo and self._btn_borde_mano.isChecked():
            self._btn_borde_mano.setChecked(False)
        self._marcando_medula = activo
        self._vista.setCursor(Qt.CursorShape.CrossCursor if activo
                              else Qt.CursorShape.ArrowCursor)

    def _alternar_borde_a_mano(self, activo):
        if activo:
            self._btn_medula.setChecked(False)
            self._marcando_borde = True
            self._puntos_a_mano = []
            self._vista.setCursor(Qt.CursorShape.CrossCursor)
            self._btn_borde_mano.setText("Terminar el borde (0 puntos)")
            return
        self._marcando_borde = False
        self._vista.setCursor(Qt.CursorShape.ArrowCursor)
        self._btn_borde_mano.setText("Marcar el borde a mano")
        for m in self._marcas_a_mano:
            self._escena.removeItem(m)
        self._marcas_a_mano = []
        if len(self._puntos_a_mano) >= 5:
            self._aviso_borde = ""
            self._poner_borde(np.array(self._puntos_a_mano))
        elif self._puntos_a_mano:
            QMessageBox.information(self, "Borde a mano",
                                    "Hacen falta al menos 5 puntos; se mantiene el borde anterior.")
        self._puntos_a_mano = []

    def _clic_en_imagen(self, xs, ys):
        if self._marcando_borde:
            self._puntos_a_mano.append((xs / self._f, ys / self._f))
            marca = QGraphicsEllipseItem(-3, -3, 6, 6)
            marca.setPos(xs, ys)
            marca.setBrush(QBrush(QColor("#2ecc71")))
            marca.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
            marca.setZValue(20)
            self._escena.addItem(marca)
            self._marcas_a_mano.append(marca)
            self._btn_borde_mano.setText(
                f"Terminar el borde ({len(self._puntos_a_mano)} puntos)")
            return
        usa_borde = self._activo("forma") or self._activo("medula")
        if usa_borde and (self._marcando_medula or self._medula is None):
            self._poner_medula(xs / self._f, ys / self._f, origen="mano")
            self._btn_medula.setChecked(False)

    def _movio_algo(self, _m):
        if not self._centro_a_mano:
            self._centro_automatico()
        self._actualizar()

    def _movio_centro(self, _m):
        self._centro_a_mano = True
        self._actualizar()

    def _movio_medula(self, _m):
        if self._medula_origen == "radios":
            self._medula_origen = "radios, corregida a mano"
        elif not self._medula_origen:
            self._medula_origen = "mano"
        self._actualizar()

    # ------------------------------------------------------------------
    # Cálculo y dibujo
    # ------------------------------------------------------------------
    def resultados(self) -> dict:
        """Forma y médula de la rodela completa ({} si no hay borde)."""
        if not self._borde_listo or len(self._manijas_borde) < 3:
            return {}
        borde_mm = self._borde_px() / self._px_mm
        centro = (np.array([self._centro.pos().x(), self._centro.pos().y()])
                  / self._f / self._px_mm) if self._centro is not None else None
        if self._medula is None:
            res = _exc.indices_contorno(borde_mm, centro if centro is not None
                                        else borde_mm.mean(axis=0))
            for k in ("medula_mm", "medula_relativa", "medula_angulo"):
                res[k] = np.nan
            res["centro"] = centro
            return res
        med = np.array([self._medula.pos().x(), self._medula.pos().y()]) / self._f / self._px_mm
        return _exc.indices_rodela(borde_mm, med, centro=centro)

    def _actualizar(self):
        if not hasattr(self, "_chk"):
            return          # todavía construyendo la ventana
        if self._borde_listo and self._manijas_borde:
            pts = [m.pos() for m in self._manijas_borde]
            camino = QPainterPath(pts[0])
            for p in pts[1:]:
                camino.lineTo(p)
            camino.closeSubpath()
            self._linea_borde.setPath(camino)
            borde = np.array([[p.x(), p.y()] for p in pts])
            el = _exc.ajustar_elipse(borde) if len(borde) >= 5 else None
            cam_el = QPainterPath()
            if el is not None:
                cx, cy, a, b, th = el
                t = np.linspace(0, 2 * np.pi, 120)
                xs = cx + a * np.cos(t) * np.cos(th) - b * np.sin(t) * np.sin(th)
                ys = cy + a * np.cos(t) * np.sin(th) + b * np.sin(t) * np.cos(th)
                cam_el.moveTo(xs[0], ys[0])
                for x, y in zip(xs[1:], ys[1:]):
                    cam_el.lineTo(x, y)
            self._linea_elipse.setPath(cam_el)
            cam_m = QPainterPath()
            if self._medula is not None and self._centro is not None:
                cam_m.moveTo(self._centro.pos())
                cam_m.lineTo(self._medula.pos())
            self._linea_medula.setPath(cam_m)
        r = self.resultados()
        L = []
        if (self._activo("forma") or self._activo("medula")) and self._aviso_borde:
            L.append(f"<span style='color:#c0392b;'>{self._aviso_borde}</span>")
        if self._activo("forma") and r:
            if r.get("forma") == "elipse":
                L.append(f"<b>Forma:</b> elipse de excentricidad <b>{_n(r['excentricidad'], 2)}</b> "
                         f"(0 = círculo), razón de ejes {_n(r['razon_ejes'], 2)}, ejes de "
                         f"{_n(r['eje_mayor_mm'], 1)} × {_n(r['eje_menor_mm'], 1)} mm.")
            if np.isfinite(r.get("diametro_max_mm", np.nan)):
                L.append(f"Diámetros por el centro: de {_n(r['diametro_min_mm'], 1)} a "
                         f"{_n(r['diametro_max_mm'], 1)} mm (razón "
                         f"{_n(r['diametro_min_mm'] / r['diametro_max_mm'], 2)}). Centro "
                         + ("corregido a mano." if self._centro_a_mano
                            else "automático, el centroide del contorno."))
        if self._activo("medula") and r:
            if np.isfinite(r.get("medula_relativa", np.nan)):
                L.append(f"<b>Médula:</b> a <b>{_n(r['medula_relativa'], 2)}</b> del camino del "
                         f"centro al borde (0 = centrada, 1 = en el borde), a "
                         f"{_n(r['medula_mm'], 1)} mm del centro, hacia los "
                         f"{_n(r['medula_angulo'], 0)}° (0° a la derecha, en sentido "
                         f"antihorario). Origen: {self._medula_origen}.")
            else:
                L.append("<b>Médula:</b> falta marcarla. Pulsa «Marcar la médula» y haz "
                         "clic sobre ella.")
            if self._analisis_radios.get("dispersion_medula_mm", 0) > _exc.DISPERSION_MEDULA_MM:
                L.append(f"<span style='color:#c0392b;'>Los radios no parten del mismo punto "
                         f"(se separan hasta "
                         f"{_n(self._analisis_radios['dispersion_medula_mm'], 1)} mm): revisa "
                         f"la médula.</span>")
        if self._activo("anual"):
            L.append(self._texto_anual())
        if self._activo("inclinacion"):
            L.append(self._texto_inclinacion())
        if not any(self._activo(k) for k in self._chk):
            L.append("Marca arriba lo que quieres calcular.")
        self._lbl.setText("<br><br>".join(x for x in L if x))

    def _texto_anual(self) -> str:
        serie = self._analisis_radios.get("serie")
        if serie is None or serie.empty:
            return ""
        m = serie["medula_relativa"].dropna()
        if m.empty:
            return ""
        n = len(self._radios)
        forma = "una elipse" if n >= 5 else "un círculo, porque hay menos de cinco radios"
        return (f"<b>Año a año</b> ({n} radios, borde de cada año aproximado con "
                f"{forma}): la médula está a {_n(m.iloc[0], 2)} del borde en "
                f"{m.index[0]} y a {_n(m.iloc[-1], 2)} en {m.index[-1]}; el máximo, "
                f"{_n(m.max(), 2)}, en {int(m.idxmax())}. Ver la pestaña «Año a año».")

    def _texto_inclinacion(self) -> str:
        inc = self._incl
        if inc is None:
            return ""
        if not inc["pares"] or inc["motivo"]:
            extra = (" Prueba con «Todos los pares»."
                     if inc["modo"] != "todos" and len(self._radios) >= 2 else "")
            return (f"<b>Año de inclinación:</b> "
                    f"{inc['motivo'] or 'sin pares para comparar.'}{extra}")
        par = self._par_actual()
        if par["anio"] is None:
            return (f"<b>Año de inclinación:</b> el par {par['ancho']}–{par['otro']} "
                    f"tiene {par['n_anios']} años en común; hacen falta al menos "
                    f"{2 * par['ventana'] + 1}.")
        varios = len(inc["pares"]) > 1
        p = par.get("p_corregida", par["p"]) if varios else par["p"]
        if p < 0.05:
            juicio, col = "cambio claro", "#5cb85c"
        elif p < 0.10:
            juicio, col = "cambio posible", "#f0ad4e"
        else:
            juicio, col = "no se distingue de la variación normal", "#d9534f"
        t = (f"<b>Año de inclinación:</b> par <b>{par['ancho']}</b> (ancho) – "
             f"<b>{par['otro']}</b>, a {_n(par['angulo'], 0)}° ({par['tipo']}). El mayor "
             f"aumento del índice empieza en <b>{par['anio']}</b>: pasa de "
             f"{_n(par['antes'], 2)} a {_n(par['despues'], 2)} en promedio, con ventanas de "
             f"{par['ventana']} años. <span style='color:{col};'><b>{juicio}</b> "
             f"({_fmt_p(p)}"
             + (f", corregida por elegir entre {len(inc['pares'])} pares" if varios else "")
             + ").</span>")
        t += (f"<br><span style='color:{color_secundario()}; font-size:10px;'>El año "
              "es aproximado (±3 años en la mayoría de los casos simulados): úsalo para "
              "ir a mirar la madera de reacción en la imagen.</span>")
        return t

    # ------------------------------------------------------------------
    # Guardar
    # ------------------------------------------------------------------
    def estado(self) -> dict:
        """Lo corregido, en px de la imagen completa, para guardarlo."""
        e = dict(self._estado_inicial)
        if self._borde_listo:
            e["borde"] = self._borde_px().round(1).tolist()
            if self._centro_a_mano and self._centro is not None:
                e["centro"] = [self._centro.pos().x() / self._f,
                               self._centro.pos().y() / self._f]
            else:
                e.pop("centro", None)
        if self._medula is not None:
            e["medula"] = [self._medula.pos().x() / self._f, self._medula.pos().y() / self._f]
            e["medula_origen"] = self._medula_origen
        return e

    def _exportar(self):
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Exportar excentricidad",
            os.path.join(self._carpeta, f"{self._codigo}_excentricidad.csv"),
            "CSV (*.csv)", options=QFileDialog.Option.DontUseNativeDialog)
        if not ruta:
            return
        if not ruta.lower().endswith(".csv"):
            ruta += ".csv"
        guardados = self.exportar_a(ruta)
        QMessageBox.information(self, "Exportado",
                                "Guardado:\n" + "\n".join(os.path.basename(x) for x in guardados))

    def exportar_a(self, ruta: str) -> list[str]:
        """Escribe el resumen en `ruta` y, si corresponde, `_anual.csv` y
        `_pares.csv` al lado. Solo con lo que está marcado."""
        r = self.resultados()
        campos = [("codigo", self._codigo)]
        if self._activo("forma") and r:
            campos += [("excentricidad_forma", r.get("excentricidad")),
                       ("razon_ejes", r.get("razon_ejes")),
                       ("eje_mayor_mm", r.get("eje_mayor_mm")),
                       ("eje_menor_mm", r.get("eje_menor_mm")),
                       ("diametro_max_mm", r.get("diametro_max_mm")),
                       ("diametro_min_mm", r.get("diametro_min_mm")),
                       ("centro", "a mano" if self._centro_a_mano else "centroide")]
        if self._activo("medula") and r:
            campos += [("medula_relativa", r.get("medula_relativa")),
                       ("medula_mm", r.get("medula_mm")),
                       ("medula_angulo", r.get("medula_angulo")),
                       ("medula_origen", self._medula_origen or "sin marcar")]
        par = self._par_actual() if self._activo("inclinacion") else None
        if par is not None:
            varios = len(self._incl["pares"]) > 1
            campos += [("inclinacion_pares", self._combo_modo.currentData()),
                       ("radio_ancho", par["ancho"]), ("radio_otro", par["otro"]),
                       ("angulo_par", par["angulo"]), ("tipo_par", par["tipo"]),
                       ("ventana_anios", par["ventana"]),
                       ("anio_inclinacion", par["anio"]),
                       ("indice_antes", par["antes"]), ("indice_despues", par["despues"]),
                       ("p", par["p"]),
                       ("p_corregida", par.get("p_corregida") if varios else None)]
        with open(ruta, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow([c for c, _ in campos])
            w.writerow([_celda(v) for _, v in campos])
        guardados = [ruta]
        anual = []
        if par is not None:
            ind = _exc.indice_par(self._radios[par["i"]], self._radios[par["j"]])
            anual.append(ind.rename(columns={"anual": "indice_anual",
                                             "acumulado": "indice_acumulado"}))
        if self._activo("anual"):
            serie = self._analisis_radios.get("serie")
            if serie is not None and not serie.empty:
                anual.append(serie.add_suffix("_anual"))
        if anual:
            df = pd.concat(anual, axis=1).sort_index()
            df.index.name = "anio"
            r2 = ruta[:-4] + "_anual.csv"
            df.round(4).to_csv(r2)
            guardados.append(r2)
        if par is not None and len(self._incl["pares"]) > 1:
            cols = ["ancho", "otro", "angulo", "tipo", "anio", "antes", "despues",
                    "cambio", "z", "p", "p_corregida", "ventana", "n_anios"]
            r3 = ruta[:-4] + "_pares.csv"
            pd.DataFrame(self._incl["pares"])[cols].round(4).to_csv(r3, index=False)
            guardados.append(r3)
        return guardados

    def _guardar_imagen(self):
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Guardar imagen con el contorno",
            os.path.join(self._carpeta, f"{self._codigo}_excentricidad.png"),
            "PNG (*.png)", options=QFileDialog.Option.DontUseNativeDialog)
        if not ruta:
            return
        if not ruta.lower().endswith(".png"):
            ruta += ".png"
        rect = self._escena.itemsBoundingRect()
        img = QImage(int(rect.width()), int(rect.height()), QImage.Format.Format_ARGB32)
        img.fill(QColor("white"))
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._escena.render(p, target=img.rect().toRectF(), source=rect)
        p.end()
        if not img.save(ruta):
            QMessageBox.warning(self, "Error", "No se pudo guardar la imagen.")
