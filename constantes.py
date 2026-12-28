# =============================================================================
# constantes.py — Configuración global de la Plataforma Dendrocronológica
# Centraliza todos los valores "mágicos" del proyecto para facilitar
# mantenimiento y futuros ajustes sin buscar en múltiples archivos.
# =============================================================================

# --- Resolución y escala ---
DPI_DEFECTO = 2400
MM_POR_PULGADA = 25.4
PIXELES_POR_MM_DEFECTO = DPI_DEFECTO / MM_POR_PULGADA  # ≈ 94.49

# --- Formato Tucson (.rwl) ---
TUCSON_VALOR_FIN = -9999       # Marca fin de serie
TUCSON_VALOR_FALTANTE = 9999   # Año sin dato
TUCSON_VALOR_999 = 998         # Valor 999 codificado (colisiona con marcador)
TUCSON_MAX_CHARS_ID = 8        # Longitud máxima del identificador de serie
TUCSON_DIVISOR = 1000.0        # mm ↔ milésimas de mm (µm); escala que DPI escribe
                               # y fallback de lectura si no se deduce la precisión

# --- Historial / Deshacer ---
MAX_PASOS_HISTORIAL = 50

# --- Tolerancias de interacción (en píxeles de pantalla, se escalan con zoom) ---
TOLERANCIA_CLICK_PUNTO = 15    # px — para seleccionar/arrastrar/borrar un punto
TOLERANCIA_CLICK_SEGMENTO = 20 # px — para insertar un punto sobre un segmento

# --- Ventana deslizante de co-datación ---
VENTANA_COFECHADO_DEFECTO = 40
OVERLAP_MINIMO_ANALISIS = 10   # Años mínimos de solapamiento para calcular r
OVERLAP_MINIMO_GRAFICO = 5    # Años mínimos para subventanas del motor split-window

# Solape mínimo para DATAR UNA SERIE FLOTANTE. Es mucho más alto que
# OVERLAP_MINIMO_ANALISIS a propósito: al deslizar una serie por cientos de
# posiciones, las de los extremos tienen poquísimo solape y ahí la correlación
# alcanza valores altos por puro azar. Medido con una serie de 310 anillos
# desplazada 300 años, usando diferencias-log: con solape mínimo de 10 años el
# desfase VERDADERO caía al cuarto puesto, detrás de tres posiciones de 10 a 20
# años de solape. Es el valor por omisión de `xdate.floater` en dplR.
OVERLAP_MINIMO_FLOTANTE = 50
RANGO_SHIFT_SIMULADOR = 5      # ±años que prueba el simulador de anillos

# --- Umbrales estadísticos por defecto (panel co-datación) ---
UMBRAL_ANCLA_DEFECTO = 0.40    # r mínimo para considerar un segmento "cofechado"
UMBRAL_DESFASE_DEFECTO = 0.25  # r máximo para considerar un segmento "con error"
UMBRAL_MEJORA_DEFECTO = 0.35   # Mejora de r mínima para sugerir cambio

# --- Supresión de no-máximos en detección de anomalías ---
VENTANA_SUPRESION_ANOMALIAS = 7  # Años de radio para suprimir duplicados

# --- Tipos de anomalía: clave → (icono, etiqueta, color_hex) ---
# Fuente única de verdad — importar desde aquí en todos los módulos.
TIPOS_ANOMALIA: dict[str, tuple[str, str, str]] = {
    "frost_ring":  ("❄",  "Frost ring",    "#00BFFF"),
    "light_ring":  ("☀",  "Light ring",    "#FFD700"),
    "fire":        ("🔥", "Fuego",         "#FF4500"),
    "compression": ("▼",  "Comp. madera",  "#FF6600"),
    "tension":     ("▲",  "Tensión",       "#9933CC"),
    "false_ring":  ("⊘",  "Falso anillo",  "#3399FF"),
    "wedge":       ("◆",  "Cuña",          "#CCAA00"),
    "resin":       ("●",  "Resina",        "#8B4513"),
    "event":       ("★",  "Otro/Genérico", "#CC0000"),
}

# --- Especie de la muestra ---
# La misma lista y la misma marca de «sin anotar» que DendroLen: los dos
# programas escriben la especie en el archivo .anom.json y conviene que el
# nombre salga igual. Las que escriba el usuario se agregan aparte.
ESPECIE_SIN_REGISTRO = "No registrada"
ESPECIES: list[str] = [
    "Nothofagus obliqua",
    "Nothofagus pumilio",
    "Nothofagus dombeyi",
    "Araucaria araucana",
    "Fitzroya cupressoides",
    "Pilgerodendron uviferum",
    "Austrocedrus chilensis",
    "Polylepis tarapacana",
    "Cryptocarya alba",
]

# --- Colores (RGB tuples para pyqtgraph) ---
COLORES_SERIES = [
    (255, 51, 51),
    (51, 136, 255),
    (51, 204, 51),
    (255, 204, 51),
    (204, 51, 255),
]
COLORES_SERIES_INACTIVAS = [
    (51, 204, 51),
    (255, 204, 51),
    (204, 51, 255),
    (255, 102, 0),
]

COLOR_PUNTO_ACTIVO = "#FF3333"
COLOR_LINEA_ACTIVA = "#3388FF"
COLOR_SALTO = "#FFD700"
COLOR_GUIA = "#aaaaaa"
COLOR_CALIBRACION = "#33FF33"
COLOR_PUNTO_INACTIVO = "#5cb85c"
COLOR_EWLW           = "#FF8C00"   # naranja — límite earlywood/latewood

# --- Marcadores de décadas en la imagen ---
INTERVALO_MARCADOR_DECADA = 10
INTERVALO_MARCADOR_CINCUENTENA = 50
INTERVALO_MARCADOR_CENTENA = 100

# =============================================================================
# --- Identidad de la aplicación y recursos ---
# =============================================================================
import os as _os
import sys as _sys

APP_NOMBRE = "Dendro Pixel Interface"
APP_SIGLA = "DPI"
APP_SUITE = "MoiCedrus Dendrochronological Suite"
VERSION = "2.8.0"

# Nombres y ubicaciones posibles del ícono. Se prueban en orden porque el
# archivo vive en la raíz al correr desde el código fuente, y dentro de
# "iconos/" en el empaquetado de Windows.
_CANDIDATOS_ICONO = (
    "dpi.ico",
    _os.path.join("iconos", "dpi.ico"),
    "dpi_icon.ico",
    _os.path.join("iconos", "dpi_icon.ico"),
    "dpi.png",
    _os.path.join("iconos", "dpi.png"),
)


def _base_recursos() -> str:
    """Carpeta donde buscar recursos: _MEIPASS si está empaquetado, si no
    la carpeta de este archivo."""
    base = getattr(_sys, "_MEIPASS", None)
    if base:
        return base
    return _os.path.dirname(_os.path.abspath(__file__))


def ruta_icono() -> str:
    """Ruta absoluta al ícono de la aplicación, o cadena vacía si no existe."""
    base = _base_recursos()
    for nombre in _CANDIDATOS_ICONO:
        ruta = _os.path.join(base, nombre)
        if _os.path.exists(ruta):
            return ruta
    return ""


def icono_app():
    """QIcon de la aplicación (vacío si no se encontró el archivo)."""
    from PyQt6.QtGui import QIcon
    ruta = ruta_icono()
    return QIcon(ruta) if ruta else QIcon()


def pixmap_icono(lado: int = 200):
    """QPixmap del ícono al tamaño pedido, tomando la MAYOR resolución
    interna disponible. QPixmap(archivo.ico) carga solo la variante de
    16x16, que al escalarla sale pixelada."""
    from PyQt6.QtCore import Qt, QSize
    from PyQt6.QtGui import QPixmap
    ruta = ruta_icono()
    if not ruta:
        return QPixmap()
    ico = icono_app()
    tamanos = ico.availableSizes()
    if tamanos:
        mayor = max(tamanos, key=lambda s: s.width() * s.height())
        pix = ico.pixmap(mayor)
    else:
        pix = QPixmap(ruta)
    if pix.isNull():
        return pix
    return pix.scaled(QSize(lado, lado),
                      Qt.AspectRatioMode.KeepAspectRatio,
                      Qt.TransformationMode.SmoothTransformation)


def instalar_traduccion_espanol(app) -> None:
    """Instala las traducciones estándar de Qt al español.

    Sin esto, los diálogos internos de Qt (QFileDialog, QMessageBox,
    confirmaciones de sobreescritura, etc.) aparecen en INGLÉS aun
    cuando la app está completamente en español. Esto es porque Qt
    no carga traducciones automáticamente — hay que instalarlas
    explícitamente con QTranslator.

    Las traducciones se buscan en la carpeta estándar del sistema
    (QLibraryInfo.TranslationsPath); si no están, se ignora en silencio y
    solo los diálogos internos quedan en inglés. Los archivos son
    qtbase_es.qm (QFileDialog, QMessageBox, botones estándar) y qt_es.qm
    (catálogo legacy de Qt 5).
    """
    from PyQt6.QtCore import QTranslator, QLocale, QLibraryInfo

    ruta_traducciones = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    locale = QLocale(QLocale.Language.Spanish)

    # Mantener referencias en el app para que no se recolecten
    app._traducciones_qt = []
    for prefijo in ("qtbase", "qt"):
        tr = QTranslator(app)
        if tr.load(locale, prefijo, "_", ruta_traducciones):
            app.installTranslator(tr)
            app._traducciones_qt.append(tr)


def configurar_aplicacion(app) -> None:
    """Todo lo que la aplicación necesita antes de mostrar una ventana.

    Vive aquí, y no en main_anillos, porque lo usan los dos puntos de
    entrada: run_dpi.py, que muestra el splash y no puede importar
    main_anillos antes de tiempo, y main_anillos.py. Cuando cada uno lo hacía
    por su cuenta divergieron: arrancando por run_dpi.py los diálogos de Qt
    salían en inglés.
    """
    app.setApplicationName(APP_SIGLA)
    app.setApplicationDisplayName(APP_NOMBRE)
    app.setApplicationVersion(VERSION)
    if ruta_icono():
        app.setWindowIcon(icono_app())
    # Identificador de escritorio. En Wayland el compositor no puede leer el
    # ícono desde la ventana como hacía X11: busca un archivo .desktop cuyo
    # nombre coincida con este identificador y saca el ícono de ahí. Sin esta
    # línea el ícono sale en la ventana pero no en el dock.
    app.setDesktopFileName("moicedrus-dpi")
    instalar_traduccion_espanol(app)

# Archivos de series que se pueden cargar o arrastrar a la pestaña COFECHA.
EXTENSIONES_SERIES = (".rwl", ".txt", ".csv", ".tsv", ".xlsx", ".xls", ".ods")
