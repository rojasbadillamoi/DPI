"""
modulo_autodeteccion.py — Detección automática de límites de anillos

Pipeline:
  1. Usuario marca médula y corteza con 2 clics (modo MODO_AUTODETECT)
  2. Se extrae el perfil de intensidad a lo largo de esa línea,
     promediando una banda de N píxeles de ancho (configurable)
  3. Se detectan mínimos/máximos locales según parámetros de especie
  4. Se colocan los puntos automáticamente en la VistaInteractiva
  5. El usuario corrige con las herramientas existentes

Perfiles de especie se guardan en species_profiles.json junto al ejecutable.

Desde la 2.8.0 un perfil puede traer además lo que la especie aprendió de
radios ya medidos («entrenado», ver modulo_entrenamiento): el filtro que
mejor muestra sus límites y la firma de un límite. Si lo trae y está en
uso, la autodetección busca esa firma en vez de los valles.
"""

import os
import json
import math
import logging

import cv2
import numpy as np
from scipy.signal import find_peaks, savgol_filter

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QComboBox, QSpinBox, QDoubleSpinBox, QCheckBox,
    QDialogButtonBox, QGroupBox, QSlider, QMessageBox,
    QInputDialog, QFormLayout, QWidget,
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QPen, QColor

import json_seguro as _js
import estilos_graficos as _gr

import pyqtgraph as pg

logger = logging.getLogger(__name__)

# ------------------------------------------------------------------
# Rutas del archivo de perfiles
# ------------------------------------------------------------------
# Hay DOS archivos, y la distinción importa:
#
#   · el de FÁBRICA viaja junto al programa y es de solo lectura. Cuando DPI
#     se instala con el .deb o con el instalador de Windows queda en una
#     carpeta del sistema que pertenece a root (/usr/lib/... o Program Files).
#   · el del USUARIO vive en su carpeta personal y es donde se guarda todo lo
#     que afine.
#
# Antes había uno solo, el de al lado del programa. Corriendo desde el código
# fuente funcionaba, pero instalado el usuario no tiene permiso de escritura
# ahí: creaba un perfil de especie, pulsaba guardar, no veía ningún error
# —el fallo solo iba al registro— y al reiniciar el perfil no estaba.
_DIR = os.path.dirname(os.path.abspath(__file__))
RUTA_PERFILES_FABRICA = os.path.join(_DIR, "species_profiles.json")


def _carpeta_config() -> str:
    """Carpeta de configuración del usuario, según el estándar de cada sistema."""
    if os.name == "nt":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    else:
        base = (os.environ.get("XDG_CONFIG_HOME")
                or os.path.join(os.path.expanduser("~"), ".config"))
    return os.path.join(base, "moicedrus-dpi")


RUTA_PERFILES = os.path.join(_carpeta_config(), "species_profiles.json")

# Perfil por defecto (coníferas con escáner plano)
PERFIL_DEFECTO = {
    "canal":           "gray",   # "gray" | "red" | "green" | "blue"
    "invertir":        False,    # True si los límites son claros (madera temprana oscura)
    "suavizado":       7,        # Ventana Savitzky-Golay (px, impar)
    "prominencia":     12.0,     # Prominencia mínima del pico (0-255)
    "anchura_min_px":  15,       # Ancho mínimo del anillo en píxeles
    "anchura_max_px":  3000,     # Ancho máximo del anillo en píxeles
    "banda_px":        5,        # Semi-ancho de la banda de muestreo
}


# =============================================================================
# GESTIÓN DE PERFILES DE ESPECIE
# =============================================================================

def modelo_activo(perfil: dict) -> dict | None:
    """Lo aprendido por la especie, si lo tiene y está en uso."""
    modelo = (perfil or {}).get("entrenado")
    if modelo and (perfil or {}).get("usar_entrenado", True):
        return modelo
    return None


def aviso_resolucion(modelo: dict, pixeles_por_mm: float) -> str:
    """Aviso si la imagen tiene una resolución muy distinta de las imágenes
    con que se aprendió. En las pruebas, lo aprendido en imágenes de ~4 px/mm
    no encontró nada en escaneos de 94,5 px/mm, aunque la firma se lleve a
    la escala de la imagen."""
    paso = float((modelo or {}).get("paso_mm") or 0)
    if paso <= 0 or not pixeles_por_mm or pixeles_por_mm <= 0:
        return ""
    ppm_modelo = 1.0 / paso
    r = pixeles_por_mm / ppm_modelo
    if 0.5 <= r <= 2.0:
        return ""
    return (f"Lo aprendido viene de imágenes de {ppm_modelo:.1f} px/mm y esta tiene "
            f"{pixeles_por_mm:.1f} px/mm. Con resoluciones tan distintas suele no "
            "servir: entrena la especie con imágenes de esta resolución.")


def _leer(ruta: str) -> dict:
    try:
        with open(ruta, "r", encoding="utf-8") as f:
            datos = json.load(f)
        return datos if isinstance(datos, dict) else {}
    except FileNotFoundError:
        return {}
    except (json.JSONDecodeError, OSError) as exc:
        logger.warning("No se pudo leer %s: %s", ruta, exc)
        return {}


def cargar_perfiles() -> dict:
    """Perfiles de fábrica más los del usuario, que mandan sobre los de fábrica.

    Se combinan en vez de elegir uno: así el usuario conserva lo suyo y además
    recibe los perfiles nuevos que traiga cada versión del programa. Si edita
    un perfil de fábrica, su versión es la que vale.
    """
    perfiles = {"Conífera (defecto)": PERFIL_DEFECTO.copy()}
    perfiles.update(_leer(RUTA_PERFILES_FABRICA))
    perfiles.update(_leer(RUTA_PERFILES))
    return perfiles


def guardar_perfiles(perfiles: dict):
    """Guarda los perfiles en la carpeta del usuario.

    Escritura atómica: son ajustes que se afinan especie por especie, y
    perderlos por un guardado a medias obliga a rehacer ese trabajo a mano.
    """
    try:
        os.makedirs(os.path.dirname(RUTA_PERFILES), exist_ok=True)
        _js.guardar_json(RUTA_PERFILES, perfiles)
    except Exception as exc:
        logger.error("No se pudo guardar %s: %s", RUTA_PERFILES, exc)
        raise


# =============================================================================
# EXTRACCIÓN DE PERFIL DE INTENSIDAD
# =============================================================================

def extraer_perfil(
    imagen_bgr: np.ndarray,
    p_inicio: tuple[float, float],
    p_fin: tuple[float, float],
    canal: str,
    banda_px: int,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Extrae el perfil de intensidad a lo largo del segmento p_inicio→p_fin.

    Promedia `banda_px` píxeles a cada lado de la línea (perpendicular)
    para reducir el ruido de la textura local.

    Devuelve:
        distancias_px : posición a lo largo del radio (en píxeles)
        intensidades  : valor de intensidad promediado (0-255 float)
    """
    h, w = imagen_bgr.shape[:2]

    x0, y0 = p_inicio
    x1, y1 = p_fin
    longitud = math.hypot(x1 - x0, y1 - y0)
    if longitud < 2:
        return np.array([]), np.array([])

    # Solo el recorte que cubre la línea y su banda. Antes se convertía la
    # imagen entera a números de 8 bytes en cada autodetección: en un
    # escaneo de 20 000 × 25 000 px eran 4,3 GB para leer unos milímetros.
    m = int(banda_px) + 2
    cx0 = max(0, int(math.floor(min(x0, x1))) - m)
    cy0 = max(0, int(math.floor(min(y0, y1))) - m)
    cx1 = min(w, int(math.ceil(max(x0, x1))) + m + 1)
    cy1 = min(h, int(math.ceil(max(y0, y1))) + m + 1)
    if cx1 <= cx0 or cy1 <= cy0:
        return np.array([]), np.array([])
    recorte = imagen_bgr[cy0:cy1, cx0:cx1]

    # Canal de imagen
    if canal == "gray":
        img = cv2.cvtColor(recorte, cv2.COLOR_BGR2GRAY).astype(float)
    elif canal == "red":
        img = recorte[:, :, 2].astype(float)
    elif canal == "green":
        img = recorte[:, :, 1].astype(float)
    elif canal == "blue":
        img = recorte[:, :, 0].astype(float)
    else:
        img = cv2.cvtColor(recorte, cv2.COLOR_BGR2GRAY).astype(float)

    n_muestras = int(longitud)
    # Vector unitario a lo largo del radio
    ux = (x1 - x0) / longitud
    uy = (y1 - y0) / longitud
    # Vector perpendicular
    px_v = -uy
    py_v = ux

    distancias = np.arange(n_muestras, dtype=float)
    intensidades = np.zeros(n_muestras, dtype=float)
    conteo = np.zeros(n_muestras, dtype=int)

    for offset in range(-banda_px, banda_px + 1):
        xs = x0 + distancias * ux + offset * px_v
        ys = y0 + distancias * uy + offset * py_v
        # Solo píxeles dentro de la imagen
        mask = (xs >= 0) & (xs < w - 1) & (ys >= 0) & (ys < h - 1)
        xi = xs[mask].astype(int) - cx0
        yi = ys[mask].astype(int) - cy0
        intensidades[mask] += img[yi, xi]
        conteo[mask] += 1

    validos = conteo > 0
    intensidades[validos] /= conteo[validos]
    return distancias[validos], intensidades[validos]


# =============================================================================
# DETECCIÓN DE PICOS
# =============================================================================

def detectar_limites(
    distancias: np.ndarray,
    intensidades: np.ndarray,
    perfil: dict,
) -> np.ndarray:
    """
    Detecta los límites de anillos en el perfil de intensidad.

    Devuelve array de posiciones en píxeles (a lo largo del radio)
    donde se encuentran los límites detectados.
    """
    if len(intensidades) < 10:
        return np.array([])

    señal = intensidades.copy()

    # Invertir si los límites son más claros que el interior
    if perfil.get("invertir", False):
        señal = 255.0 - señal

    # Suavizado Savitzky-Golay para preservar la forma de los picos
    ventana = perfil.get("suavizado", 7)
    ventana = max(3, ventana if ventana % 2 == 1 else ventana + 1)
    if len(señal) > ventana:
        try:
            señal = savgol_filter(señal, window_length=ventana, polyorder=2)
        except Exception:
            pass

    # Invertir para buscar mínimos como picos
    señal_inv = -señal

    prominencia = perfil.get("prominencia", 12.0)
    ancho_min   = perfil.get("anchura_min_px", 15)
    ancho_max   = perfil.get("anchura_max_px", 3000)

    picos, props = find_peaks(
        señal_inv,
        prominence=prominencia,
        distance=ancho_min,
        width=(1, ancho_max),
    )

    if len(picos) == 0:
        return np.array([])

    return distancias[picos]


# =============================================================================
# CONVERSIÓN DE POSICIONES → COORDENADAS DE ESCENA
# =============================================================================

def posiciones_a_coordenadas(
    posiciones_px: np.ndarray,
    p_inicio: tuple[float, float],
    p_fin: tuple[float, float],
) -> list[tuple[float, float]]:
    """
    Convierte posiciones a lo largo del radio (en píxeles de imagen)
    a coordenadas (x, y) de la escena Qt.
    """
    x0, y0 = p_inicio
    x1, y1 = p_fin
    longitud = math.hypot(x1 - x0, y1 - y0)
    if longitud == 0:
        return []
    ux = (x1 - x0) / longitud
    uy = (y1 - y0) / longitud
    return [(x0 + d * ux, y0 + d * uy) for d in posiciones_px]


# =============================================================================
# DIÁLOGO DE CONFIGURACIÓN DE ESPECIE
# =============================================================================

class DialogoEspecie(QDialog):
    """Editor de parámetros para un perfil de especie."""

    def __init__(self, nombre: str, perfil: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Configurar especie: {nombre}")
        self.setMinimumWidth(400)
        self._perfil = perfil.copy()

        layout = QVBoxLayout(self)

        if perfil.get("entrenado"):
            nota = QLabel("Búsqueda de valles: se usa solo si se desmarca "
                          "«Usar lo aprendido» (abajo).")
            nota.setWordWrap(True)
            nota.setStyleSheet("color: #888;")
            layout.addWidget(nota)

        form = QFormLayout()

        # Canal
        self.combo_canal = QComboBox()
        self.combo_canal.addItems(["gray", "red", "green", "blue"])
        self.combo_canal.setCurrentText(perfil.get("canal", "gray"))
        self.combo_canal.setToolTip(
            "Canal de color a analizar.\n"
            "gray: escala de grises (más común)\n"
            "green: útil en algunas latifoliadas teñidas"
        )
        form.addRow("Canal de imagen:", self.combo_canal)

        # Invertir
        self.chk_invertir = QCheckBox("Invertir señal")
        self.chk_invertir.setChecked(perfil.get("invertir", False))
        self.chk_invertir.setToolTip(
            "Activar si los límites de anillo son MÁS CLAROS que el interior.\n"
            "Común en algunas latifoliadas y preparaciones con tinción invertida."
        )
        form.addRow("Polaridad:", self.chk_invertir)

        # Suavizado
        self.spin_suavizado = QSpinBox()
        self.spin_suavizado.setRange(3, 51)
        self.spin_suavizado.setSingleStep(2)
        self.spin_suavizado.setValue(perfil.get("suavizado", 7))
        self.spin_suavizado.setToolTip(
            "Ventana de suavizado Savitzky-Golay (píxeles, debe ser impar).\n"
            "Valores mayores: ignora variaciones pequeñas (útil para anillos amplios).\n"
            "Valores menores: más sensible al detalle (útil para anillos estrechos)."
        )
        form.addRow("Suavizado (px):", self.spin_suavizado)

        # Prominencia
        self.spin_prom = QDoubleSpinBox()
        self.spin_prom.setRange(1.0, 100.0)
        self.spin_prom.setSingleStep(1.0)
        self.spin_prom.setValue(perfil.get("prominencia", 12.0))
        self.spin_prom.setToolTip(
            "Profundidad mínima del valle para ser considerado límite de anillo (0-255).\n"
            "Aumentar si detecta demasiados anillos falsos.\n"
            "Disminuir si se pierden anillos reales."
        )
        form.addRow("Prominencia mínima:", self.spin_prom)

        # Ancho mínimo
        self.spin_amin = QSpinBox()
        self.spin_amin.setRange(1, 500)
        self.spin_amin.setValue(perfil.get("anchura_min_px", 15))
        self.spin_amin.setToolTip(
            "Distancia mínima entre dos límites consecutivos (píxeles).\n"
            "= ancho mínimo de anillo en píxeles.\n"
            "Aumentar para especies de crecimiento lento o alto DPI."
        )
        form.addRow("Ancho mínimo anillo (px):", self.spin_amin)

        # Ancho máximo
        self.spin_amax = QSpinBox()
        self.spin_amax.setRange(10, 10000)
        self.spin_amax.setValue(perfil.get("anchura_max_px", 3000))
        self.spin_amax.setToolTip(
            "Distancia máxima entre límites consecutivos (píxeles).\n"
            "Aumentar para árboles de crecimiento muy rápido."
        )
        form.addRow("Ancho máximo anillo (px):", self.spin_amax)

        # Banda de muestreo
        self.spin_banda = QSpinBox()
        self.spin_banda.setRange(0, 50)
        self.spin_banda.setValue(perfil.get("banda_px", 5))
        self.spin_banda.setToolTip(
            "Píxeles a cada lado de la línea central para promediar.\n"
            "0 = solo la línea exacta (rápido pero ruidoso).\n"
            "5-10 = bueno para escáner plano.\n"
            "Aumentar si la imagen tiene mucho ruido de textura."
        )
        form.addRow("Banda de muestreo (px):", self.spin_banda)

        # Lo aprendido con 🎓 Entrenar. Estos parámetros son los de la
        # búsqueda de valles, que se usa cuando la especie no aprendió nada
        # o cuando se desmarca «Usar lo aprendido».
        self._olvidar = False
        self.chk_entrenado = None
        modelo = perfil.get("entrenado")
        grp = QGroupBox("Lo aprendido de radios ya medidos (🎓 Entrenar)")
        lg = QVBoxLayout(grp)
        if modelo:
            from modulo_entrenamiento import nombre_filtro
            em = modelo.get("error_mm")
            txt = (f"Aprendió ({modelo.get('fecha', '?')}) con "
                   f"{modelo.get('n_limites', 0)} límites de "
                   f"{modelo.get('n_radios', 0)} radios. Filtro: "
                   f"<b>{nombre_filtro(modelo.get('canal', '?'))}</b>, franja de "
                   f"{2 * int(modelo.get('banda_px', 5)) + 1} px. En la prueba "
                   f"encontró {100 * modelo.get('encontrados', 0):.0f} % de los "
                   f"límites y {100 * modelo.get('falsos', 0):.0f} % de lo que marcó "
                   f"sobraba" + (f"; error medio {1000 * em:.0f} µm." if em else "."))
            lbl = QLabel(txt)
            lbl.setWordWrap(True)
            lg.addWidget(lbl)
            self.chk_entrenado = QCheckBox("Usar lo aprendido en la autodetección")
            self.chk_entrenado.setChecked(perfil.get("usar_entrenado", True))
            self.chk_entrenado.setToolTip(
                "Desmarcado, la autodetección vuelve a buscar valles con los\n"
                "parámetros de arriba, sin borrar lo aprendido.")
            lg.addWidget(self.chk_entrenado)
            btn = QPushButton("Olvidar lo aprendido")
            btn.setToolTip("Borra lo aprendido de este perfil al aceptar.")
            btn.clicked.connect(self._marcar_olvido)
            self._btn_olvidar = btn
            lg.addWidget(btn)
        else:
            lbl = QLabel("Todavía no aprendió nada. Con 🎓 Entrenar aprende de "
                         "radios ya medidos qué filtro y qué forma tienen sus límites.")
            lbl.setWordWrap(True)
            lg.addWidget(lbl)
        layout.addLayout(form)
        layout.addWidget(grp)

        botones = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)
        layout.addWidget(botones)

    def _marcar_olvido(self):
        self._olvidar = True
        self._btn_olvidar.setText("Se olvidará al aceptar")
        self._btn_olvidar.setEnabled(False)
        if self.chk_entrenado is not None:
            self.chk_entrenado.setChecked(False)
            self.chk_entrenado.setEnabled(False)

    def obtener_perfil(self) -> dict:
        suav = self.spin_suavizado.value()
        if suav % 2 == 0:
            suav += 1
        # Se parte del perfil original: antes se devolvía uno nuevo solo con
        # estos campos, y cualquier otra cosa guardada en el perfil (como lo
        # aprendido) se perdía al pulsar Aceptar.
        perfil = dict(self._perfil)
        perfil.update({
            "canal":          self.combo_canal.currentText(),
            "invertir":       self.chk_invertir.isChecked(),
            "suavizado":      suav,
            "prominencia":    self.spin_prom.value(),
            "anchura_min_px": self.spin_amin.value(),
            "anchura_max_px": self.spin_amax.value(),
            "banda_px":       self.spin_banda.value(),
        })
        if self._olvidar:
            perfil.pop("entrenado", None)
            perfil.pop("usar_entrenado", None)
        elif self.chk_entrenado is not None:
            perfil["usar_entrenado"] = self.chk_entrenado.isChecked()
        return perfil


# =============================================================================
# DIÁLOGO DE PREVIEW Y AJUSTE DE SENSIBILIDAD
# =============================================================================

class DialogoPreviewDeteccion(QDialog):
    """
    Muestra el perfil de intensidad extraído con los límites detectados
    y permite al usuario ajustar la prominencia en tiempo real antes
    de aceptar la detección.
    """

    def __init__(
        self,
        distancias: np.ndarray,
        intensidades: np.ndarray,
        perfil: dict,
        pixeles_por_mm: float,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Preview — Ajustar detección")
        self.setMinimumSize(700, 420)

        self._distancias    = distancias
        self._intensidades  = intensidades
        self._perfil        = perfil.copy()
        self._ppm           = pixeles_por_mm
        self._posiciones    = np.array([])

        layout = QVBoxLayout(self)

        # Gráfico del perfil
        self._plot = pg.PlotWidget(title="Perfil de intensidad a lo largo del radio")
        _gr.aplicar_a_pyqtgraph(self._plot)
        self._plot.showGrid(x=True, y=True, alpha=0.3)
        self._plot.setLabel("bottom", "Distancia (mm)")
        self._plot.setLabel("left",   "Intensidad")
        layout.addWidget(self._plot)

        # Controles de ajuste rápido
        grp = QGroupBox("Ajuste de sensibilidad")
        form = QFormLayout(grp)

        self.slider_prom = QSlider(Qt.Orientation.Horizontal)
        self.slider_prom.setRange(1, 100)
        self.slider_prom.setValue(int(perfil.get("prominencia", 12)))
        self.lbl_prom = QLabel(str(self.slider_prom.value()))
        self.slider_prom.valueChanged.connect(self._on_prom_changed)
        fila_prom = QWidget(); hl = QHBoxLayout(fila_prom)
        hl.addWidget(self.slider_prom); hl.addWidget(self.lbl_prom)
        form.addRow("Prominencia mínima:", fila_prom)

        self.spin_banda = QSpinBox()
        self.spin_banda.setRange(0, 50)
        self.spin_banda.setValue(perfil.get("banda_px", 5))
        self.spin_banda.setToolTip("Banda de muestreo — requiere re-extraer el perfil.")
        form.addRow("Banda de muestreo (px):", self.spin_banda)

        self.lbl_count = QLabel("Anillos detectados: —")
        self.lbl_count.setStyleSheet("font-weight: bold; font-size: 13px;")
        form.addRow(self.lbl_count)

        layout.addWidget(grp)

        botones = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)
        layout.addWidget(botones)

        self._actualizar()

    def _on_prom_changed(self, val: int):
        self.lbl_prom.setText(str(val))
        self._perfil["prominencia"] = float(val)
        self._actualizar()

    def _actualizar(self):
        self._posiciones = detectar_limites(
            self._distancias, self._intensidades, self._perfil
        )
        self._redibujar()
        n = len(self._posiciones)
        self.lbl_count.setText(f"Anillos detectados: {n}")

    def _redibujar(self):
        self._plot.clear()
        if len(self._distancias) == 0:
            return

        # Eje en mm
        dist_mm = self._distancias / self._ppm if self._ppm > 0 else self._distancias

        # Perfil suavizado
        señal = self._intensidades.copy()
        if self._perfil.get("invertir", False):
            señal = 255.0 - señal
        ventana = self._perfil.get("suavizado", 7)
        ventana = max(3, ventana if ventana % 2 == 1 else ventana + 1)
        if len(señal) > ventana:
            try:
                señal_s = savgol_filter(señal, window_length=ventana, polyorder=2)
            except Exception:
                señal_s = señal
        else:
            señal_s = señal

        self._plot.plot(dist_mm, self._intensidades,
                        pen=pg.mkPen("#555555", width=1), name="Raw")
        self._plot.plot(dist_mm, señal_s,
                        pen=pg.mkPen("#3388FF", width=2), name="Suavizado")

        # Líneas verticales en cada límite detectado
        for pos in self._posiciones:
            pos_mm = pos / self._ppm if self._ppm > 0 else pos
            self._plot.addItem(
                pg.InfiniteLine(pos=pos_mm, angle=90,
                                pen=pg.mkPen("#FF4444", width=1.5,
                                             style=Qt.PenStyle.DashLine))
            )

    def obtener_posiciones(self) -> np.ndarray:
        return self._posiciones

    def obtener_prominencia_final(self) -> float:
        return float(self.slider_prom.value())

    def obtener_banda_final(self) -> int:
        return self.spin_banda.value()


# =============================================================================
# VISTA PREVIA CON LO APRENDIDO
# =============================================================================

class DialogoPreviewEntrenado(QDialog):
    """Vista previa de la autodetección cuando la especie aprendió de radios
    medidos.

    Arriba, el filtro aprendido a lo largo de la línea; abajo, cuánto se
    parece la madera a la firma de un límite en cada punto. Hay un límite
    propuesto en cada máximo de parecido sobre el umbral. El umbral viene
    aprendido; moverlo solo cambia esta vez.

    El sentido importa: la firma de muchas especies no es simétrica, y leída
    al revés pone cada límite unos píxeles corrido. Se deduce de Dir y de los
    clics, y «⇄ Invertir sentido» lo corrige si quedó mal.
    """

    def __init__(self, calcular, med_a_cor: bool, pixeles_por_mm: float,
                 especie: str, modelo: dict, parent=None):
        super().__init__(parent)
        from modulo_entrenamiento import nombre_filtro
        self.setWindowTitle(f"Vista previa — lo aprendido de «{especie}»")
        self.setMinimumSize(760, 560)
        self._calcular = calcular
        self._med_a_cor = bool(med_a_cor)
        self._ppm = pixeles_por_mm if pixeles_por_mm and pixeles_por_mm > 0 else 1.0
        self._modelo = modelo
        self._res = None
        self._filtro = nombre_filtro(modelo.get("canal", "gris"))

        lay = QVBoxLayout(self)
        n_img = int(modelo.get("n_imagenes", 0) or 0)
        info = QLabel(
            f"Filtro <b>{self._filtro}</b> · aprendido con "
            f"{modelo.get('n_limites', 0)} límites"
            + (f" de {n_img} {'imagen' if n_img == 1 else 'imágenes'}" if n_img else "")
            + f" ({modelo.get('fecha', '')}). "
            "Hay un límite en cada máximo de parecido que pasa el umbral. "
            f"<span style='color:gray'>Sirve para «{especie}»: en otra especie puede "
            "acertar menos que el método de siempre.</span>")
        info.setWordWrap(True)
        lay.addWidget(info)
        aviso = aviso_resolucion(modelo, self._ppm if pixeles_por_mm else 0.0)
        if aviso:
            lbl = QLabel(f"⚠ {aviso}")
            lbl.setWordWrap(True)
            lbl.setStyleSheet("color: #ffa500;")
            lay.addWidget(lbl)

        self._plot_perfil = pg.PlotWidget(title=f"{self._filtro} a lo largo de la línea")
        _gr.aplicar_a_pyqtgraph(self._plot_perfil)
        self._plot_perfil.showGrid(x=True, y=True, alpha=0.3)
        self._plot_perfil.setLabel("left", "Valor")
        lay.addWidget(self._plot_perfil, 1)

        self._plot_par = pg.PlotWidget(title="Parecido con la firma de un límite")
        _gr.aplicar_a_pyqtgraph(self._plot_par)
        self._plot_par.showGrid(x=True, y=True, alpha=0.3)
        self._plot_par.setLabel("bottom", "Distancia desde el primer clic (mm)")
        self._plot_par.setLabel("left", "Parecido")
        self._plot_par.setYRange(-0.2, 1.0)
        self._plot_par.setXLink(self._plot_perfil)
        lay.addWidget(self._plot_par, 1)

        grp = QGroupBox("Ajuste")
        form = QFormLayout(grp)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 95)
        self.slider.setValue(int(round(100 * float(modelo.get("umbral", 0.5)))))
        self.lbl_umbral = QLabel("")
        self.slider.valueChanged.connect(self._redibujar)
        fila = QWidget()
        hl = QHBoxLayout(fila)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.addWidget(self.slider)
        hl.addWidget(self.lbl_umbral)
        form.addRow("Umbral de parecido:", fila)
        fila2 = QWidget()
        hl2 = QHBoxLayout(fila2)
        hl2.setContentsMargins(0, 0, 0, 0)
        self.lbl_sentido = QLabel("")
        btn = QPushButton("⇄ Invertir sentido")
        btn.setToolTip(
            "Si los límites propuestos quedan todos corridos hacia el mismo\n"
            "lado, el sentido está al revés: la firma se leyó de la corteza\n"
            "a la médula o viceversa.")
        btn.clicked.connect(self._invertir)
        hl2.addWidget(self.lbl_sentido, 1)
        hl2.addWidget(btn)
        form.addRow("Sentido:", fila2)
        self.lbl_count = QLabel("")
        self.lbl_count.setStyleSheet("font-weight: bold; font-size: 13px;")
        form.addRow(self.lbl_count)
        lay.addWidget(grp)

        botones = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)
        lay.addWidget(botones)
        self._recalcular()

    def _recalcular(self):
        self._res = self._calcular(self._med_a_cor)
        self.lbl_sentido.setText(
            "del primer clic al segundo: médula → corteza" if self._med_a_cor
            else "del primer clic al segundo: corteza → médula")
        self._redibujar()

    def _invertir(self):
        self._med_a_cor = not self._med_a_cor
        self._recalcular()

    def umbral(self) -> float:
        return self.slider.value() / 100.0

    def obtener_posiciones(self) -> np.ndarray:
        if self._res is None or len(self._res["picos"]) == 0:
            return np.array([])
        return self._res["picos"][self._res["alturas"] >= self.umbral()]

    def sentido(self) -> bool:
        return self._med_a_cor

    def _redibujar(self, *_):
        u = self.umbral()
        self.lbl_umbral.setText(f"{u:.2f}".replace(".", ","))
        r = self._res
        self._plot_perfil.clear()
        self._plot_par.clear()
        if r is None or len(r["distancias"]) == 0:
            self.lbl_count.setText("No se pudo leer la línea.")
            return
        x = r["distancias"] / self._ppm
        self._plot_perfil.plot(x, r["perfil"], pen=pg.mkPen("#3388FF", width=1.5))
        # Sin dato en los bordes (la firma no cabe): se deja el hueco en vez
        # de dibujar una raya vertical hasta cero.
        self._plot_par.plot(x, r["puntaje"], pen=pg.mkPen("#2ecc71", width=1.5),
                            connect="finite")
        self._plot_par.addItem(pg.InfiniteLine(
            pos=u, angle=0, pen=pg.mkPen("#FF8C00", width=1.2, style=Qt.PenStyle.DashLine)))
        pos = self.obtener_posiciones()
        for p in pos:
            for plot in (self._plot_perfil, self._plot_par):
                plot.addItem(pg.InfiniteLine(
                    pos=p / self._ppm, angle=90,
                    pen=pg.mkPen("#FF4444", width=1.2, style=Qt.PenStyle.DashLine)))
        self.lbl_count.setText(f"Anillos detectados: {len(pos)}")
