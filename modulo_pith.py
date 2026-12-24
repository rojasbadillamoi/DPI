"""
modulo_pith.py — Estimación de anillos faltantes hacia la médula.

Tres métodos combinables:
  1. Geométrico por arco: 3+ clics sobre el arco interno visible → ajuste de
     círculo por mínimos cuadrados → radio del árbol → distancia faltante.
  2. DAP manual: el usuario ingresa el diámetro a la altura del pecho (mm)
     cuando no hay curvatura visible (tarugos rectos).
  3. Serie de referencia: en vez de usar el ancho promedio de los N anillos
     internos como constante, escala cada anillo estimado según el patrón
     de crecimiento relativo de la referencia en los años que faltan. Sirve
     la referencia del panel del gráfico, otro radio medido o un archivo nuevo.

El resultado (pith_offset) se guarda con el radio y en el sidecar .anom.json.
Los años de los anillos medidos no cambian.
"""

import math
import logging
import numpy as np
import pandas as pd

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QSpinBox, QDoubleSpinBox, QGroupBox, QFormLayout,
    QDialogButtonBox, QComboBox, QCheckBox, QTabWidget,
    QWidget, QMessageBox, QSizePolicy,
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QPen, QColor, QBrush

from estilos import SECUNDARIO_QSS
import estilos_graficos as _gr

import pyqtgraph as pg

logger = logging.getLogger(__name__)


# =============================================================================
# MATEMÁTICA DE AJUSTE DE CÍRCULO
# =============================================================================

def ajustar_circulo_minimos_cuadrados(
    puntos: list[tuple[float, float]]
) -> tuple[float, float, float] | None:
    """
    Ajusta el mejor círculo a N≥3 puntos por mínimos cuadrados algebraicos
    (método Pratt / Taubin linearizado — robusto y sin iteración).

    Devuelve (cx, cy, radio) en las mismas unidades que los puntos,
    o None si los puntos son colineales o insuficientes.
    """
    if len(puntos) < 3:
        return None

    pts = np.array(puntos, dtype=float)
    x, y = pts[:, 0], pts[:, 1]

    # Sistema lineal: x² + y² = 2·cx·x + 2·cy·y + (r²−cx²−cy²)
    # → A·[cx, cy, c]ᵀ = b   donde c = r²−cx²−cy²
    A = np.column_stack([2*x, 2*y, np.ones(len(x))])
    b = x**2 + y**2

    try:
        result, _, _, _ = np.linalg.lstsq(A, b, rcond=None)
    except np.linalg.LinAlgError:
        return None

    cx, cy, c = result
    r2 = c + cx**2 + cy**2
    if r2 <= 0:
        return None

    return float(cx), float(cy), float(math.sqrt(r2))


def _contar_hacia_medula(distancia_mm: float, ancho_de) -> float:
    """Cuántos anillos caben en `distancia_mm` si el k-ésimo que falta, desde
    lo medido hacia la médula, mide `ancho_de(k)`. Con la fracción del último."""
    acum, k = 0.0, 0
    while k < 500:
        ancho = max(0.05, float(ancho_de(k)))
        if acum + ancho >= distancia_mm:
            return k + (distancia_mm - acum) / ancho
        acum += ancho
        k += 1
    return float(k)


def cobertura_referencia(serie_ref: pd.Series | None, anio_primero: int | None) -> int:
    """Cuántos años seguidos tiene la referencia justo antes del primer anillo
    medido, que son los que sirven para estimar. 0 si no sirve."""
    if serie_ref is None or anio_primero is None:
        return 0
    anios, n = set(int(a) for a in serie_ref.index), 0
    while anio_primero - 1 - n in anios:
        n += 1
    return n


def estimar_anillos_faltantes(
    distancia_faltante_mm: float,
    anchos_mm: list[float],
    anio_primero: int | None = None,
    serie_ref: pd.Series | None = None,
    salto: int = 0,
    radio_interno_mm: float | None = None,
    metodo_calculo: str = "rg",
) -> dict:
    """
    Estima cuántos anillos faltan entre el primer anillo medido y la médula,
    a partir de N anillos medidos cerca de ella.

    Parámetros
    ----------
    distancia_faltante_mm : desde el primer anillo medido hasta la médula.
    anchos_mm             : anchos (mm) de los N anillos, desde el más cercano
                            a la médula hacia la corteza.
    anio_primero          : año del primer anillo medido (el más interno).
    serie_ref             : serie con índice=año y valores=ancho. Se usa si
                            tiene años anteriores a `anio_primero`.
    salto                 : cuántos anillos medidos hay entre la médula y el
                            primero de los N (0 si son los más internos).
    radio_interno_mm      : distancia de la médula al borde interno de los N
                            anillos, para el área basal. Por omisión, la que
                            falta.
    metodo_calculo        : "rg", "bai" o "promedio".

    Devuelve un dict (vacío si no se puede calcular) con:
      - n_media       : RG, distancia ÷ ancho promedio
      - n_bai         : área basal que falta ÷ área promedio de los N anillos
      - n_promedio    : promedio de los dos (Altman et al. 2016)
      - n_tendencia   : extrapolando la tendencia de los N anillos
      - n_referencia  : con la serie de referencia, o None si no sirve
      - ref_cubiertos : cuántos de los años que faltan tiene la referencia; en
                        los demás se usa el ancho promedio
      - n_elegido     : el que se propone: la referencia si sirve, y si no, el
                        de `metodo_calculo`
      - elegido       : "referencia", "rg", "bai" o "promedio"
      - ancho_medio, ancho_tendencia_en0 (mm)
      - incertidumbre_min y _max : con los percentiles 75 y 25 de los anchos
    """
    if not anchos_mm or distancia_faltante_mm <= 0:
        return {}
    todos = np.array(anchos_mm, dtype=float)
    pos = np.flatnonzero(todos > 0)
    if len(pos) == 0:
        return {}
    arr = todos[pos]

    # ── RG: promedio simple ───────────────────────────────────────────────
    ancho_medio = float(np.mean(arr))
    n_media = distancia_faltante_mm / ancho_medio

    # ── BAI: área basal ───────────────────────────────────────────────────
    r0 = distancia_faltante_mm if radio_interno_mm is None else radio_interno_mm
    bai = math.pi * ((r0 + float(arr.sum())) ** 2 - r0 ** 2) / len(arr)
    n_bai = math.pi * distancia_faltante_mm ** 2 / bai

    # ── Tendencia lineal, extrapolada hacia la médula ─────────────────────
    if len(arr) >= 3:
        coef = np.polyfit(pos.astype(float), arr, 1)
        n_tendencia = _contar_hacia_medula(
            distancia_faltante_mm, lambda k: np.polyval(coef, -1 - salto - k))
        ancho_tendencia_en0 = float(np.polyval(coef, 0))
    else:
        n_tendencia, ancho_tendencia_en0 = n_media, ancho_medio

    # ── Serie de referencia ───────────────────────────────────────────────
    n_referencia, ref_cubiertos = None, 0
    if cobertura_referencia(serie_ref, anio_primero):
        ref = serie_ref.clip(lower=0.01)
        # La referencia se lleva a la escala del radio comparando los MISMOS
        # años. Con su promedio general, una serie con tendencia de edad (otro
        # radio del árbol, por ejemplo) quedaba mal escalada.
        anios_n = [anio_primero + salto + int(i) for i in pos]
        comunes = [(w, float(ref.loc[a])) for a, w in zip(anios_n, arr) if a in ref.index]
        if len(comunes) >= 3:
            escala = sum(w for w, _ in comunes) / sum(r for _, r in comunes)
        else:
            escala = ancho_medio / float(ref.mean())

        def ancho_ref(k):
            a = anio_primero - 1 - k
            return float(ref.loc[a]) * escala if a in ref.index else ancho_medio

        n_referencia = _contar_hacia_medula(distancia_faltante_mm, ancho_ref)
        ref_cubiertos = sum(1 for k in range(math.ceil(n_referencia))
                            if anio_primero - 1 - k in ref.index)

    n_promedio = (n_media + n_bai) / 2.0
    if n_referencia is not None:
        elegido, n_elegido = "referencia", n_referencia
    else:
        elegido = metodo_calculo if metodo_calculo in ("bai", "promedio") else "rg"
        n_elegido = {"rg": n_media, "bai": n_bai, "promedio": n_promedio}[elegido]

    # ── Incertidumbre ─────────────────────────────────────────────────────
    p25 = float(np.percentile(arr, 25))
    p75 = float(np.percentile(arr, 75))

    return {
        "n_media":              round(n_media, 1),
        "n_bai":                round(n_bai, 1),
        "n_promedio":           round(n_promedio, 1),
        "n_tendencia":          round(n_tendencia, 1),
        "n_referencia":         round(n_referencia, 1) if n_referencia is not None else None,
        "ref_cubiertos":        ref_cubiertos,
        "n_elegido":            round(n_elegido, 1),
        "elegido":              elegido,
        "ancho_medio":          round(ancho_medio, 3),
        "ancho_tendencia_en0":  round(ancho_tendencia_en0, 3),
        "incertidumbre_min":    round(distancia_faltante_mm / p75, 1),
        "incertidumbre_max":    round(distancia_faltante_mm / p25, 1),
    }


# =============================================================================
# MODO INTERACTIVO: MARCA DE PUNTOS EN EL LIENZO
# (se gestiona desde VistaInteractiva, igual que MODO_AUTODETECT)
# =============================================================================

MODO_PITH = 9   # Nuevo modo para marcar puntos del arco


# =============================================================================
# DIÁLOGO DE RESULTADOS
# =============================================================================

class DialogoEstimacionPith(QDialog):
    """
    Muestra los resultados de la estimación de anillos faltantes y
    permite al usuario elegir qué valor aplicar.

    Señal aplicar_offset(n_anillos: int) emitida al aceptar.
    """

    aplicar_offset = pyqtSignal(int)

    def __init__(
        self,
        resultados: dict,
        radio_px: float,
        distancia_faltante_px: float,
        pixeles_por_mm: float,
        n_anillos_internos: int,
        nombre_referencia: str | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Estimación de anillos faltantes hacia la médula")
        self.setMinimumWidth(600)
        self._resultados = resultados
        self._ppm = pixeles_por_mm

        layout = QVBoxLayout(self)

        # ── Datos geométricos ─────────────────────────────────────────────
        grp_geo = QGroupBox("Geometría estimada")
        fg = QFormLayout(grp_geo)
        radio_mm = radio_px / pixeles_por_mm
        dist_mm  = distancia_faltante_px / pixeles_por_mm
        fg.addRow("Radio del arco (o del árbol, por DAP):",
                  QLabel(f"<b>{radio_mm:.1f} mm</b>  ({radio_mm*2:.1f} mm diámetro)"))
        fg.addRow("Distancia faltante hasta médula:",
                  QLabel(f"<b>{dist_mm:.1f} mm</b>"))
        fg.addRow("Anillos medidos usados:",
                  QLabel(f"{n_anillos_internos}"))
        fg.addRow("Ancho promedio de esos anillos:",
                  QLabel(f"{resultados.get('ancho_medio', 0):.3f} mm"))
        layout.addWidget(grp_geo)

        # ── Resultados por método ─────────────────────────────────────────
        grp_res = QGroupBox("Estimaciones")
        fr = QFormLayout(grp_res)

        n_med  = resultados.get("n_media", 0)
        n_tend = resultados.get("n_tendencia", 0)
        n_ref  = resultados.get("n_referencia")
        n_bai  = resultados.get("n_bai", 0)
        n_prom = resultados.get("n_promedio", 0)
        n_min  = resultados.get("incertidumbre_min", 0)
        n_max  = resultados.get("incertidumbre_max", 0)

        lbl_med = QLabel(f"<b>{n_med:.1f}</b>  anillos")
        lbl_med.setToolTip("Distancia faltante ÷ ancho promedio de los anillos medidos usados")
        fr.addRow("RG (promedio simple):", lbl_med)

        fr.addRow("BAI (área basal):", QLabel(f"<b>{n_bai:.1f}</b>  anillos"))
        fr.addRow("Promedio RG+BAI:", QLabel(f"<b>{n_prom:.1f}</b>  anillos"))

        lbl_tend = QLabel(f"<b>{n_tend:.1f}</b>  anillos")
        lbl_tend.setToolTip("Extrapolación lineal de la tendencia de crecimiento interno")
        fr.addRow("Tendencia extrapolada:", lbl_tend)

        if n_ref is not None:
            cubiertos, total = resultados.get("ref_cubiertos", 0), math.ceil(n_ref)
            lbl_ref = QLabel(f"<b>{n_ref:.1f}</b>  anillos  ·  {nombre_referencia}"
                             + ("" if cubiertos >= total else
                                f" (tiene {cubiertos} de esos {total} años)"))
            lbl_ref.setToolTip(
                "Anchos de la serie de referencia en los años que faltan, llevados al\n"
                "crecimiento de este radio. En los años que la referencia no tiene se\n"
                "usa el ancho promedio.")
            fr.addRow("Serie de referencia:", lbl_ref)
        elif nombre_referencia:
            fr.addRow("Serie de referencia:", QLabel(
                f"— {nombre_referencia} no tiene los años que faltan"))
        else:
            fr.addRow("Serie de referencia:", QLabel("— (sin referencia)"))

        lbl_rango = QLabel(f"{n_min:.0f} – {n_max:.0f}  anillos")
        lbl_rango.setStyleSheet(f"color: {SECUNDARIO_QSS};")
        lbl_rango.setToolTip("Rango basado en los percentiles 25–75 de los anchos usados")
        fr.addRow("Rango de incertidumbre:", lbl_rango)

        layout.addWidget(grp_res)

        # ── Selector de valor a aplicar ───────────────────────────────────
        grp_sel = QGroupBox("Valor a aplicar")
        fs = QFormLayout(grp_sel)

        self.spin_offset = QSpinBox()
        self.spin_offset.setRange(0, 999)
        self.spin_offset.setValue(max(0, round(resultados.get("n_elegido", n_med))))
        self.spin_offset.setToolTip(
            "Cuántos anillos faltan entre el primer anillo medido y la médula.\n"
            "Se anota con el radio: no se agregan anillos a la serie ni cambian\n"
            "los años de los medidos."
        )
        fs.addRow("Anillos faltantes a aplicar:", self.spin_offset)

        # Botones rápidos para cada método
        fila_rapida = QHBoxLayout()
        fila_rapida.setSpacing(4)
        for etiqueta, valor in [
            ("RG", round(n_med)),
            ("BAI", round(n_bai)),
            ("RG+BAI", round(n_prom)),
            ("Tendencia", round(n_tend)),
        ] + ([("Referencia", round(n_ref))] if n_ref is not None else []):
            btn = QPushButton(f"{etiqueta}: {valor}")
            btn.setFixedHeight(24)
            btn.setStyleSheet("padding:2px 6px; min-width:0px;")
            btn.clicked.connect(lambda _, v=valor: self.spin_offset.setValue(v))
            fila_rapida.addWidget(btn)
        fs.addRow("Atajos:", fila_rapida)

        self.check_marcar_estimada = QCheckBox(
            "Marcar médula como 'estimada' (no presente físicamente)"
        )
        self.check_marcar_estimada.setChecked(True)
        self.check_marcar_estimada.setToolTip(
            "Actualiza el checkbox 🌱 Médula en la barra y lo guarda en el sidecar\n"
            "con el flag 'pith_estimated: true' para distinguirla de médula real."
        )
        fs.addRow("", self.check_marcar_estimada)

        layout.addWidget(grp_sel)

        # ── Gráfico de los anchos internos + tendencia ────────────────────
        self._grafico = pg.PlotWidget(title="Anchos de los anillos medidos usados")
        _gr.aplicar_a_pyqtgraph(self._grafico)
        self._grafico.showGrid(x=True, y=True, alpha=0.3)
        self._grafico.setLabel("bottom", "Posición (0 = el más cercano a la médula)")
        self._grafico.setLabel("left", "Ancho (mm)")
        self._grafico.setMinimumHeight(150)
        self._grafico.setMaximumHeight(200)
        layout.addWidget(self._grafico)

        # ── Botones ───────────────────────────────────────────────────────
        btns = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok |
            QDialogButtonBox.StandardButton.Cancel
        )
        btns.button(QDialogButtonBox.StandardButton.Ok).setText("Aceptar")
        btns.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        btns.accepted.connect(self._al_aceptar)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

    def poblar_grafico(self, anchos: list[float]):
        """Dibuja los anchos internos y la línea de tendencia."""
        if not anchos:
            return
        arr = np.array(anchos, dtype=float)
        xs  = np.arange(len(arr), dtype=float)

        self._grafico.plot(xs, arr,
                           pen=None, symbol="o", symbolSize=7,
                           symbolBrush="#5bc0de", symbolPen=None)
        self._grafico.plot(xs, arr,
                           pen=pg.mkPen("#5bc0de", width=1.5))

        if len(arr) >= 3:
            coef = np.polyfit(xs, arr, 1)
            # Extender la línea hacia la izquierda (hacia la médula), que es
            # la extrapolación de `n_tendencia`
            n_ext = int(self._resultados.get("n_tendencia", len(arr)))
            xs_ext = np.linspace(-n_ext, len(arr) - 1, 200)
            ys_ext = np.polyval(coef, xs_ext)
            self._grafico.plot(xs_ext, ys_ext,
                               pen=pg.mkPen("#f0ad4e", width=1.5,
                                            style=Qt.PenStyle.DashLine))
            # Línea vertical en x=0 (límite de lo medido)
            self._grafico.addLine(
                x=0, pen=pg.mkPen("#888888", width=1, style=Qt.PenStyle.DotLine))

    def _al_aceptar(self):
        self.aplicar_offset.emit(self.spin_offset.value())
        self.accept()

    @property
    def offset_elegido(self) -> int:
        return self.spin_offset.value()

    @property
    def marcar_estimada(self) -> bool:
        return self.check_marcar_estimada.isChecked()


# =============================================================================
# DIÁLOGO DE ENTRADA: elección de método + parámetros
# =============================================================================

class DialogoMetodoPith(QDialog):
    """
    Paso previo al marcado de puntos. El usuario elige:
      - Método: geométrico (arco) o DAP manual
      - N anillos internos a usar
      - La serie de referencia: la del panel del gráfico, otro radio medido,
        una que se sube en el momento, o ninguna

    referencias : función sin argumentos que devuelve (lista, propuesta): la
                  lista de (nombre para mostrar, nombre, serie por año) y la
                  posición de la que se usa en el panel del gráfico (−1 si
                  ninguna sirve).
    cargar      : función que pide un archivo y lo deja como referencia del
                  panel del gráfico; devuelve True si se cargó.
    """

    def __init__(self, n_anillos_disponibles: int, anio_primero: int | None,
                 referencias, cargar, parent=None):
        super().__init__(parent)
        self._anio_primero = anio_primero
        self._pedir_referencias = referencias
        self._cargar_referencia = cargar
        self.setWindowTitle("Estimar anillos faltantes hacia la médula")
        # Tamaño inicial razonable (cabe la descripción sin scrollear)
        self.setMinimumWidth(500)
        self.resize(640, 640)
        # Permitir que el usuario redimensione la ventana — el texto del
        # método se reacomoda con setWordWrap.
        self.setSizeGripEnabled(True)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(
            "<b>Método para estimar la distancia a la médula:</b>"
        ))

        # ── Tabs: Arco / DAP ──────────────────────────────────────────────
        self._tabs = QTabWidget()

        # Tab 1: Arco — instrucciones cortas y claras
        tab_arco = QWidget()
        fl_arco = QVBoxLayout(tab_arco)
        fl_arco.setContentsMargins(8, 8, 8, 8)
        # Instrucciones en una sola línea por punto, sin frases largas
        # que se cortaban en la versión anterior.
        instrucciones_arco = QLabel(
            "Marca <b>3 puntos</b> sobre un mismo anillo visible "
            "(cerca del 1er anillo medido):<br>"
            "• Clic izquierdo: agregar punto<br>"
            "• Más puntos = mejor ajuste<br>"
            "• Enter: confirmar &nbsp;·&nbsp; Esc: cancelar"
        )
        instrucciones_arco.setWordWrap(True)
        fl_arco.addWidget(instrucciones_arco)
        fl_arco.addStretch()
        self._tabs.addTab(tab_arco, "🔵 Por arco (3+ puntos)")

        # Tab 2: DAP — ahora en cm (es la unidad más común en dendro)
        tab_dap = QWidget()
        fl_dap = QFormLayout(tab_dap)
        fl_dap.setContentsMargins(8, 8, 8, 8)
        lbl_dap = QLabel(
            "Para tarugos sin curvatura visible.<br>"
            "Ingresa el diámetro a la altura del pecho:"
        )
        lbl_dap.setWordWrap(True)
        fl_dap.addRow(lbl_dap)
        self.spin_dap = QDoubleSpinBox()
        # DAP típicamente se reporta en CM en dendrocronología (no mm).
        # Rango razonable: 1 cm a 500 cm (5 metros, suficiente para
        # árboles gigantes).
        self.spin_dap.setRange(1.0, 500.0)
        self.spin_dap.setValue(20.0)  # 20 cm = 200 mm (default razonable)
        self.spin_dap.setSuffix(" cm")
        self.spin_dap.setDecimals(1)
        self.spin_dap.setToolTip("DAP en centímetros (diámetro total, no radio)")
        self.spin_dap.setMaximumWidth(150)  # no necesita ser tan ancho
        fl_dap.addRow("DAP:", self.spin_dap)
        self._tabs.addTab(tab_dap, "📏 Por DAP")

        # El alto que sobra es para la explicación del método, no para las pestañas
        self._tabs.setSizePolicy(QSizePolicy.Policy.Preferred,
                                 QSizePolicy.Policy.Maximum)
        layout.addWidget(self._tabs)

        # ── Parámetros comunes ────────────────────────────────────────────
        grp = QGroupBox("Parámetros de estimación")
        grp_layout = QVBoxLayout(grp)

        # Layout de formulario (parámetros principales)
        fg = QFormLayout()

        self.spin_n_internos = QSpinBox()
        self.spin_n_internos.setRange(3, min(20, max(3, n_anillos_disponibles)))
        self.spin_n_internos.setValue(min(5, n_anillos_disponibles))
        self.spin_n_internos.setMaximumWidth(100)
        self.spin_n_internos.setToolTip(
            "Número de anillos junto al arco marcado (hacia la corteza) "
            "para estimar el ancho típico."
        )
        fg.addRow("Anillos medidos a usar:", self.spin_n_internos)

        # Selector de método de cálculo
        self.combo_metodo_calc = QComboBox()
        self.combo_metodo_calc.addItem("RG — Crecimiento radial (estándar)", "rg")
        self.combo_metodo_calc.addItem("BAI — Área basal incremental", "bai")
        self.combo_metodo_calc.addItem("Promedio RG+BAI (Altman 2016)", "promedio")
        self.combo_metodo_calc.setCurrentIndex(0)  # RG por defecto
        self.combo_metodo_calc.setToolTip(
            "Método matemático para convertir la distancia faltante en "
            "cantidad de anillos."
        )
        fg.addRow("Método de cálculo:", self.combo_metodo_calc)

        # Serie de referencia: parte con la del panel del gráfico
        fila_ref = QHBoxLayout()
        self.combo_ref = QComboBox()
        self.combo_ref.setToolTip(
            "Serie con que se estima el ancho de los anillos que faltan.\n"
            "Parte con la que está de maestra en el panel del gráfico; aquí puedes\n"
            "elegir otra solo para este cálculo: un radio medido en esta imagen o\n"
            "la referencia cargada.")
        self.combo_ref.setMinimumWidth(220)
        fila_ref.addWidget(self.combo_ref, 1)
        self.btn_subir_ref = QPushButton("📂 Subir otra…")
        self.btn_subir_ref.setToolTip(
            "Cargar un archivo como referencia. Queda también en el panel del\n"
            "gráfico, en lugar de la que estuviera cargada.")
        self.btn_subir_ref.clicked.connect(self._subir_referencia)
        fila_ref.addWidget(self.btn_subir_ref)
        fg.addRow("Serie de referencia:", fila_ref)
        self.lbl_ref = QLabel()
        self.lbl_ref.setWordWrap(True)
        fg.addRow("", self.lbl_ref)
        self.combo_ref.currentIndexChanged.connect(self._describir_referencia)
        self._llenar_referencias()

        grp_layout.addLayout(fg)

        # Descripción del método seleccionado.
        # Usa setWordWrap(True) y un SizePolicy que permite achicarse Y
        # crecer según el ancho del diálogo. Como el diálogo es
        # redimensionable, el texto se re-acomoda cuando el usuario
        # cambia el tamaño de la ventana.
        self.desc_metodo = QLabel()
        self.desc_metodo.setWordWrap(True)
        # El fondo es un velo casi transparente (alfa 8/255), así que el color
        # que se ve detrás es el del tema. La letra tiene que seguirlo o queda
        # ilegible en modo claro.
        self.desc_metodo.setStyleSheet(
            "QLabel { background-color: rgba(255,255,255,8); "
            "border: 1px solid rgba(255,255,255,30); "
            "border-radius: 4px; padding: 8px; "
            f"font-size: 11px; color: {SECUNDARIO_QSS}; }}"
        )
        # MinimumExpanding en horizontal: ocupa todo el ancho disponible.
        # Preferred en vertical: la altura se ajusta al contenido cuando el
        # texto se re-acomoda al cambiar el ancho.
        self.desc_metodo.setSizePolicy(
            QSizePolicy.Policy.MinimumExpanding,
            QSizePolicy.Policy.Preferred
        )
        self.desc_metodo.setMinimumWidth(0)  # permite achicarse libremente
        self.desc_metodo.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        grp_layout.addWidget(self.desc_metodo)

        # Actualizar descripción cuando cambia la selección + setear estado inicial
        self.combo_metodo_calc.currentIndexChanged.connect(
            self._actualizar_descripcion_metodo)
        self._actualizar_descripcion_metodo()

        layout.addWidget(grp, 1)

        btns = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok |
            QDialogButtonBox.StandardButton.Cancel
        )
        btns.button(QDialogButtonBox.StandardButton.Ok).setText("Aceptar")
        btns.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

    def _llenar_referencias(self):
        """Pone en el combo las series disponibles y elige la del gráfico."""
        self._refs, propuesta = self._pedir_referencias()
        self.combo_ref.blockSignals(True)
        self.combo_ref.clear()
        self.combo_ref.addItem("Sin referencia")
        for etiqueta, _nombre, _serie in self._refs:
            self.combo_ref.addItem(etiqueta)
        self.combo_ref.setCurrentIndex(propuesta + 1)
        self.combo_ref.blockSignals(False)
        self._describir_referencia()

    def _subir_referencia(self):
        if self._cargar_referencia():
            self._llenar_referencias()

    def _describir_referencia(self):
        """Dice si la referencia elegida tiene los años que hacen falta."""
        nombre, serie = self.referencia
        primero, color = self._anio_primero, SECUNDARIO_QSS
        if serie is None:
            texto = ("Se usa el método de cálculo de arriba." if self._refs else
                     "No hay ninguna cargada: se usa el método de cálculo de arriba.")
        else:
            cubre = f"{nombre} va de {int(serie.index.min())} a {int(serie.index.max())}"
            n = cobertura_referencia(serie, primero)
            if n:
                texto = (f"{cubre}: tiene {n} año{'s' if n != 1 else ''} antes de {primero}, "
                         "tu primer anillo. El valor propuesto sale de ella.")
            else:
                color = "#f0ad4e"
                texto = (f"⚠ {cubre} y no tiene el año {primero - 1}, el anterior a tu primer "
                         "anillo: no sirve para estimar y se usará el método de cálculo. "
                         "Revisa los años del radio o elige otra.")
        self.lbl_ref.setText(texto)
        self.lbl_ref.setStyleSheet(f"font-size:11px; color:{color};")

    def _actualizar_descripcion_metodo(self):
        """Actualiza la descripción según el método seleccionado en el combo.

        El QLabel `desc_metodo` tiene setWordWrap(True), así que cuando el
        usuario redimensiona el diálogo (lo agranda o achica), el texto
        se reacomoda automáticamente al nuevo ancho. La altura del label
        se ajusta también porque el SizePolicy vertical es Preferred.
        """
        metodo = self.combo_metodo_calc.currentData()
        if metodo == "rg":
            texto = (
                "<b>RG (Radial Growth) — método estándar.</b><br>"
                "Divide la distancia faltante por el ancho promedio de los "
                "anillos medidos que se usan (los N junto al arco marcado, "
                "contando hacia la corteza). Es la misma cuenta que "
                "CooRecorder muestra como guía al marcar la médula y la de "
                "<i>yrs.to.pith</i>, de dplR."
                "<br><br>"
                "<b>Sesgo conocido:</b> tiende a <b>sobreestimar</b>, porque "
                "los anillos cercanos a la médula suelen ser más anchos que "
                "los medidos. En los robles de Altman et al. (2016), con 5 "
                "anillos, el error medio fue de 2 % de la edad del árbol si "
                "faltaba el 10 % interno y de 19 % si faltaba la mitad. En un "
                "árbol que creció suprimido de joven puede ser al revés."
            )
        elif metodo == "bai":
            texto = (
                "<b>BAI (Basal Area Increment).</b><br>"
                "Divide el área basal faltante (π × distancia²) por el "
                "incremento de área basal promedio de los anillos medidos "
                "que se usan. Toma en cuenta que un anillo más lejano de "
                "la médula representa más área que uno cercano (porque la "
                "circunferencia crece con el radio).<br><br>"
                "<b>Sesgo conocido:</b> tiende a <b>subestimar</b>, porque "
                "los anillos medidos, al estar más lejos de la médula, tienen "
                "incrementos de área mayores que los que faltan. En los "
                "robles de Altman et al. (2016), con 5 anillos, el error "
                "medio fue de 5 % de la edad del árbol si faltaba el 10 % "
                "interno y de 17 % si faltaba la mitad."
            )
        else:  # promedio
            texto = (
                "<b>Promedio RG+BAI — Altman et al. (2016).</b><br>"
                "Calcula ambos métodos y los promedia: como RG tiende a "
                "sobreestimar y BAI a subestimar, los errores se compensan "
                "en parte.<br><br>"
                "<b>Precisión:</b> en ese estudio (<i>Forest Ecology and "
                "Management</i> 380:82-89) fue el más preciso, con un error "
                "medio de <b>hasta 3,5 %</b> de la edad del árbol, y su "
                "ventaja creció con lo que faltaba de radio. Es un promedio "
                "entre árboles: en uno solo el error puede ser mayor.<br><br>"
                "<b>Límite:</b> se probó solo en roble europeo (<i>Quercus "
                "robur</i>), que crece a plena luz. Los autores piden probarlo "
                "en otras especies, sobre todo las tolerantes a la sombra."
            )
        self.desc_metodo.setText(texto)

    @property
    def metodo(self) -> str:
        return "arco" if self._tabs.currentIndex() == 0 else "dap"

    @property
    def dap_mm(self) -> float:
        # spin_dap está en CM (cambio para reflejar la unidad típica
        # usada en dendrocronología), pero el resto del programa trabaja
        # en mm. Convertir aquí: 1 cm = 10 mm.
        return self.spin_dap.value() * 10.0

    @property
    def n_internos(self) -> int:
        return self.spin_n_internos.value()

    @property
    def referencia(self) -> tuple[str | None, pd.Series | None]:
        """(nombre, serie por año) de la referencia elegida, o (None, None)."""
        i = self.combo_ref.currentIndex() - 1
        return self._refs[i][1:] if 0 <= i < len(self._refs) else (None, None)

    @property
    def metodo_calculo(self) -> str:
        """Devuelve el método de cálculo seleccionado: 'rg', 'bai' o 'promedio'."""
        return self.combo_metodo_calc.currentData()
