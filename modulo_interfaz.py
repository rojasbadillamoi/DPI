"""
modulo_interfaz.py — Modo compacto y escala de toda la interfaz.

Modo compacto
    Los botones y las pestañas de la ventana principal muestran solo su
    ícono; el nombre completo pasa a la ayuda emergente (se ve al dejar el
    mouse encima). Pensado para pantallas pequeñas o de baja resolución.
    No toca las ventanas de diálogo ni los paneles que se despliegan, que
    se abren un momento y necesitan sus palabras, ni los botones sin
    ícono, que quedan como están.

    El ícono es el símbolo con que ya empieza cada botón («💾 Exp» → «💾»).
    Si el botón tiene atajo, conserva la letra («📍 Medir (a)» → «📍 a»).
    El código del programa sigue viendo el texto completo: `text()` lo
    devuelve y `setText()` lo guarda, así que nada que dependa del texto
    de un botón cambia de comportamiento.

Escala
    Agranda o achica TODO el programa por igual: letras, botones, íconos,
    gráficos y márgenes. Qt solo puede hacerlo al arrancar (variable
    QT_SCALE_FACTOR), así que el cambio se aplica al reiniciar. Agrandar
    solo las letras en vivo dejaría cortados los campos y botones de ancho
    fijo, que hay muchos.
"""

import os
import re
import sys
import unicodedata

from PyQt6.QtCore import QEvent, QObject, QProcess, QSettings
from PyQt6.QtGui import QAction, QActionGroup
from PyQt6.QtWidgets import (
    QAbstractButton, QApplication, QHBoxLayout, QMenu, QMessageBox,
    QPushButton, QStyle, QStyleOptionButton, QTabBar, QWidget,
)

CLAVE_COMPACTO = "modo_compacto"
CLAVE_ESCALA = "escala_interfaz"
# Imágenes abiertas al reiniciar, para volver a abrirlas al arrancar.
CLAVE_REABRIR = "reabrir_imagenes"
ESCALAS = (0.75, 0.85, 1.0, 1.15, 1.25, 1.5, 1.75, 2.0)

# Propiedad que excluye un widget del modo compacto (p. ej. los títulos
# de las secciones plegables, que quedarían todos como «▶»).
SIN_COMPACTAR = "dpi_sin_compactar"

_PROP_TEXTO = "dpi_texto_completo"
# Lo lee la hoja de estilos (estilos.ESTILO_COMPACTO) para quitar el ancho
# mínimo de los botones y pestañas que muestran solo el ícono.
_PROP_ESTILO = "dpi_compacto"
_PROP_AYUDA = "dpi_ayuda_original"
# Marca que la escala la puso DPI y no el usuario desde la terminal.
_ENV_PROPIA = "DPI_ESCALA_PROPIA"
_MENU = "▾▼⌄"

# Botones que quedarían con el mismo ícono que un vecino y no se podrían
# distinguir: en modo compacto llevan una forma propia. El modo normal no
# cambia.
ICONOS_COMPACTOS = {
    # Medición: barra superior y fila de referencia
    "🔍 Auto-detectar": "🔍Auto",
    "🎨 Calcular BI": "🎨BI",
    "📊 Graficar BI": "📊BI",
    "💾 Guardar BI": "💾BI",
    "👁 Ver área BI": "👁BI",
    # Co-Datación: panel izquierdo
    "📊 Referencia": "📊Ref",
    "📊 Series múltiples vs Crono": "📊vs",
    "📊 Skeleton plot — cofechado visual": "🦴",
}

# La letra del atajo al final del texto: «📍 Medir (a)». Ver `con_atajo`.
_LETRA_ATAJO = re.compile(r"^(.*\S)\s+\(([a-z])\)$", re.DOTALL)

_activo = False
_ventana = None
_filtro = None


def _cfg() -> QSettings:
    return QSettings("MoiCedrus", "DendroAnillos")


# ── Rueda del mouse y touchpad ────────────────────────────────────────────

def factor_zoom_rueda(event, por_clic: float = 1.25) -> float | None:
    """Factor de zoom para un evento de rueda, parejo con mouse o touchpad.

    Una rueda de mouse manda ±120 por clic; un touchpad manda decenas de
    eventos chicos en cada gesto. Con un factor fijo por evento, el touchpad
    hacía un zoom desbocado. Acá el factor es proporcional al giro: con el
    touchpad, 200 px de desplazamiento duplican el zoom; con la rueda,
    `por_clic` por cada clic. Devuelve None si el evento no trae giro.
    """
    pixel = event.pixelDelta()
    angulo = event.angleDelta()
    if not pixel.isNull():
        dy = pixel.y()
        if dy == 0:
            return None
        factor = 1.0 + dy / 200.0
    elif not angulo.isNull():
        dy = angulo.y()
        if dy == 0:
            return None
        factor = por_clic ** (dy / 120.0)
    else:
        return None
    # Sin saltos enormes en un solo evento
    return max(0.5, min(2.0, factor))


class PasosRueda:
    """Convierte la rueda en pasos enteros, uno por clic de rueda.

    Para lo que avanza de a un paso (el tamaño de letra, por ejemplo): los
    deltas chicos del touchpad se acumulan hasta sumar un clic, en vez de
    contar cada evento como un paso entero.
    """

    def __init__(self):
        self._resto = 0

    def pasos(self, event) -> int:
        self._resto += event.angleDelta().y()
        n = int(self._resto / 120)
        self._resto -= n * 120
        return n


# ── Escala ────────────────────────────────────────────────────────────────

def escala_guardada() -> float:
    try:
        f = float(_cfg().value(CLAVE_ESCALA, 1.0))
    except (TypeError, ValueError):
        return 1.0
    return f if 0.5 <= f <= 3.0 else 1.0


def escala_en_uso() -> float:
    try:
        return float(os.environ.get("QT_SCALE_FACTOR", "1") or 1)
    except ValueError:
        return 1.0


def aplicar_escala_al_iniciar():
    """Fija QT_SCALE_FACTOR según la preferencia guardada. Hay que llamarla
    ANTES de crear la QApplication.

    Si el usuario ya puso QT_SCALE_FACTOR por su cuenta, se respeta. Si la
    puso DPI (al reiniciar, el proceso nuevo hereda la del viejo), manda la
    preferencia guardada, que puede haber cambiado.
    """
    propia = os.environ.pop(_ENV_PROPIA, None)
    if os.environ.get("QT_SCALE_FACTOR") and not propia:
        return
    f = escala_guardada()
    if abs(f - 1.0) > 1e-3:
        os.environ["QT_SCALE_FACTOR"] = f"{f:g}"
        os.environ[_ENV_PROPIA] = "1"
    elif propia:
        os.environ.pop("QT_SCALE_FACTOR", None)


def imagenes_abiertas(ventana) -> list[str]:
    tabs = getattr(ventana, "_tabs_imagenes", None)
    if tabs is None:
        return []
    rutas = []
    for i in range(tabs.count()):
        p = tabs.widget(i)
        ruta = getattr(p, "ruta_imagen_actual", None)
        if ruta and os.path.exists(ruta):
            # Lo medido ya se guarda solo con cada cambio; esto es por si
            # quedó algo a medio camino.
            try:
                p._guardar_estado()
            except Exception:
                pass
            rutas.append(ruta)
    return rutas


def tomar_imagenes_a_reabrir() -> list[str]:
    """Las imágenes que estaban abiertas al reiniciar (una sola vez)."""
    cfg = _cfg()
    rutas = cfg.value(CLAVE_REABRIR, [])
    cfg.remove(CLAVE_REABRIR)
    if isinstance(rutas, str):
        rutas = [rutas]
    return [r for r in (rutas or []) if isinstance(r, str) and os.path.exists(r)]


def reiniciar(ventana) -> bool:
    """Cierra DPI y lo vuelve a abrir con las mismas imágenes. Devuelve
    False si la ventana no se cerró."""
    rutas = imagenes_abiertas(ventana)
    if not ventana.close():
        return False
    if rutas:
        _cfg().setValue(CLAVE_REABRIR, rutas)
        _cfg().sync()
    if os.environ.get(_ENV_PROPIA):
        # Que el proceso nuevo lea la preferencia y no herede la escala vieja
        os.environ.pop("QT_SCALE_FACTOR", None)
        os.environ.pop(_ENV_PROPIA, None)
    if getattr(sys, "frozen", False):
        programa, args = sys.executable, sys.argv[1:]
    else:
        programa, args = sys.executable, [os.path.abspath(sys.argv[0])] + sys.argv[1:]
    QProcess.startDetached(programa, args)
    QApplication.quit()
    return True


# ── Modo compacto ─────────────────────────────────────────────────────────

def _es_simbolo(tok: str) -> bool:
    """Verdadero si el trozo no tiene letras ni números (un emoji, ⏪, ◫…)."""
    return bool(tok) and not any(
        unicodedata.category(c)[0] in "LN" for c in tok)


def con_atajo(texto: str, atajo: str) -> str:
    """El texto de un botón con la letra que se aprieta junto con Ctrl:
    («📍 Medir», «Ctrl+A») → «📍 Medir (a)»."""
    return f"{texto} ({atajo.rsplit('+', 1)[-1].lower()})"


def forma_compacta(texto: str) -> str | None:
    """El ícono de un texto de botón, o None si no tiene.

    «💾 Exp» → «💾»; «🍂 EW/LW ▾» → «🍂▾» (conserva la flecha de menú);
    «📂 .wid» → «📂.wid»; «Rehacer ⏩» → «⏩»; «Cancelar», «⚙» o «R» → None.
    Con atajo, el ícono y su letra: «📍 Medir (a)» → «📍 a».
    """
    m = _LETRA_ATAJO.match((texto or "").strip())
    if m:
        icono = forma_compacta(m.group(1))
        return f"{icono} {m.group(2)}" if icono else None
    if (texto or "").strip() in ICONOS_COMPACTOS:
        return ICONOS_COMPACTOS[texto.strip()]
    toks = (texto or "").split()
    if len(toks) < 2:
        return None
    palabras = [t for t in toks if not _es_simbolo(t)]
    if not palabras:
        return None
    if _es_simbolo(toks[0]):
        icono = toks[0]
        # «📂 .wid» → «📂.wid»: una extensión dice más que el ícono solo.
        if len(toks) == 2 and toks[1].startswith(".") and len(toks[1]) <= 5:
            return icono + toks[1]
        if len(toks[-1]) == 1 and toks[-1] in _MENU:
            icono += toks[-1]
        return icono
    if _es_simbolo(toks[-1]) and toks[-1] not in _MENU:
        return toks[-1]
    return None


def _corto(texto: str) -> str | None:
    """Lo que muestra un botón en modo compacto: su ícono, o el mismo texto
    si ya era solo un símbolo («⚙», «◄ ►»), que igual pierde el ancho
    mínimo pensado para palabras."""
    corto = forma_compacta(texto)
    if corto is None and texto.strip() and _es_simbolo(texto.strip()):
        corto = texto
    return corto


def _marcar(w: QWidget, compacto: bool):
    """Avisa a la hoja de estilos; vuelve a pulir el widget solo si cambia."""
    if bool(w.property(_PROP_ESTILO)) == compacto:
        return
    w.setProperty(_PROP_ESTILO, compacto)
    w.style().unpolish(w)
    w.style().polish(w)
    w.updateGeometry()


def _opcion(b: QAbstractButton) -> QStyleOptionButton:
    op = QStyleOptionButton()
    op.initFrom(b)
    if isinstance(b, QPushButton) and b.menu() is not None:
        op.features |= QStyleOptionButton.ButtonFeature.HasMenu
    return op


def _mostrar(b: QAbstractButton):
    completo = b.property(_PROP_TEXTO) or ""
    ayuda = b.property(_PROP_AYUDA) or ""
    corto = _corto(completo) if _activo else None
    if corto == completo:
        QAbstractButton.setText(b, completo)
        QWidget.setToolTip(b, ayuda)
    elif corto:
        QAbstractButton.setText(b, corto)
        QWidget.setToolTip(b, completo + (f"\n\n{ayuda}" if ayuda else ""))
    else:
        QAbstractButton.setText(b, completo)
        QWidget.setToolTip(b, ayuda)
    _marcar(b, bool(corto))
    if corto:
        # La hoja de estilos quita el mínimo de 80 px; sin un mínimo propio
        # del ancho del ícono, una fila apretada aplastaría el botón hasta
        # dejarlo en una raya.
        b.setMinimumWidth(b.style().sizeFromContents(
            QStyle.ContentsType.CT_PushButton, _opcion(b),
            b.fontMetrics().size(0, corto), b).width())


def _preparar_boton(b: QAbstractButton):
    """La primera vez: guarda texto y ayuda, y hace que el código siga
    leyendo y escribiendo el texto completo."""
    if b.property(SIN_COMPACTAR) or b.property(_PROP_TEXTO) is not None:
        return
    texto = QAbstractButton.text(b)
    if _corto(texto) is None:
        return
    b.setProperty(_PROP_TEXTO, texto)
    b.setProperty(_PROP_AYUDA, QWidget.toolTip(b))

    def set_text(t, b=b):
        b.setProperty(_PROP_TEXTO, t)
        _mostrar(b)

    def set_tool_tip(t, b=b):
        b.setProperty(_PROP_AYUDA, t)
        _mostrar(b)

    b.setText = set_text
    b.text = lambda b=b: b.property(_PROP_TEXTO) or ""
    b.setToolTip = set_tool_tip
    b.toolTip = lambda b=b: b.property(_PROP_AYUDA) or ""


def _pestanas(tb: QTabBar):
    """Pestañas con ícono → solo el ícono. El nombre queda en tabData (y en
    la ayuda emergente), de donde lo lee quien guarda el orden."""
    if tb.property(SIN_COMPACTAR):
        return
    alguna = False
    for i in range(tb.count()):
        completo = tb.tabData(i)
        if not isinstance(completo, str) or not completo:
            completo = tb.tabText(i)
            if forma_compacta(completo) is None:
                continue
            tb.setTabData(i, completo)
        corto = forma_compacta(completo) if _activo else None
        if corto:
            alguna = True
            tb.setTabText(i, corto)
            if not tb.tabToolTip(i):
                tb.setTabToolTip(i, completo)
        else:
            tb.setTabText(i, completo)
            if tb.tabToolTip(i) == completo:
                tb.setTabToolTip(i, "")
    _marcar(tb, alguna)


def texto_de_pestana(tb: QTabBar, i: int) -> str:
    """Nombre completo de una pestaña, esté o no compactada."""
    d = tb.tabData(i)
    return d if isinstance(d, str) and d else tb.tabText(i)


def _es_de_la_ventana(w: QWidget) -> bool:
    """Si el widget está en la ventana principal. Los diálogos y los paneles
    que se despliegan (como el de «🔧 Herramientas ▾») quedan fuera: se
    abren un momento, como un menú, y ahí conviene leer cada opción."""
    return _ventana is not None and w.window() is _ventana


def aplicar(raiz: QWidget | None = None):
    """Aplica el modo actual a `raiz` (por omisión, la ventana principal)."""
    raiz = raiz or _ventana
    if raiz is None:
        return
    for b in raiz.findChildren(QAbstractButton):
        if not _es_de_la_ventana(b):
            continue
        _preparar_boton(b)
        if b.property(_PROP_TEXTO) is not None:
            _mostrar(b)
    for tb in raiz.findChildren(QTabBar):
        if _es_de_la_ventana(tb):
            _pestanas(tb)


class _FiltroNuevos(QObject):
    """Compacta los botones que aparecen después (una imagen recién
    abierta, un panel que se arma al cargar datos)."""

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t != QEvent.Type.Polish and t != QEvent.Type.Show:
            return False
        if isinstance(obj, QAbstractButton) and _es_de_la_ventana(obj):
            _preparar_boton(obj)
            if obj.property(_PROP_TEXTO) is not None:
                _mostrar(obj)
        elif isinstance(obj, QTabBar) and _es_de_la_ventana(obj):
            _pestanas(obj)
        return False


def activo() -> bool:
    return _activo


def fijar(estado: bool):
    """Activa o desactiva el modo compacto y lo recuerda."""
    global _activo, _filtro
    _activo = bool(estado)
    _cfg().setValue(CLAVE_COMPACTO, _activo)
    app = QApplication.instance()
    if _activo and _filtro is None and app is not None:
        _filtro = _FiltroNuevos()
        app.installEventFilter(_filtro)
    elif not _activo and _filtro is not None and app is not None:
        app.removeEventFilter(_filtro)
        _filtro = None
    aplicar()


def iniciar(ventana: QWidget):
    """Registra la ventana principal y aplica el modo guardado."""
    global _ventana
    _ventana = ventana
    guardado = _cfg().value(CLAVE_COMPACTO, False)
    fijar(guardado is True or str(guardado).lower() == "true")


# ── Controles ─────────────────────────────────────────────────────────────

def _texto_escala(f: float) -> str:
    return f"{round(f * 100)} %"


def crear_controles(ventana) -> QWidget:
    """Botón de modo compacto y menú de escala, para la esquina de las
    pestañas principales (así están a mano en todas)."""
    caja = QWidget()
    lay = QHBoxLayout(caja)
    lay.setContentsMargins(0, 0, 4, 0)
    lay.setSpacing(4)

    btn_compacto = QPushButton("🤏 Compacto")
    btn_compacto.setCheckable(True)
    btn_compacto.setToolTip(
        "Muestra solo los íconos de los botones y las pestañas, para\n"
        "pantallas pequeñas. El nombre de cada uno aparece al dejar el\n"
        "mouse encima. Se recuerda para la próxima vez.")
    btn_compacto.setChecked(_activo)
    btn_compacto.toggled.connect(fijar)
    lay.addWidget(btn_compacto)

    btn_escala = QPushButton()
    btn_escala.setProperty(SIN_COMPACTAR, True)
    menu = QMenu(btn_escala)
    grupo = QActionGroup(menu)
    grupo.setExclusive(True)
    en_uso, guardada = escala_en_uso(), escala_guardada()

    def _rotular():
        g = escala_guardada()
        txt = f"🔍 {_texto_escala(en_uso)}"
        if abs(g - en_uso) > 1e-3:
            txt += f" → {_texto_escala(g)}"
        btn_escala.setText(txt)
        btn_escala.setToolTip(
            "Tamaño de todo el programa: letras, botones, íconos y gráficos.\n"
            "Se aplica al reiniciar DPI."
            + (f"\nPendiente: {_texto_escala(g)} al reiniciar." if abs(g - en_uso) > 1e-3 else ""))

    def _elegir(f):
        _cfg().setValue(CLAVE_ESCALA, f)
        _rotular()
        if abs(f - en_uso) < 1e-3:
            return
        caja_msg = QMessageBox(ventana)
        caja_msg.setIcon(QMessageBox.Icon.Question)
        caja_msg.setWindowTitle("Escala")
        caja_msg.setText(
            f"El programa se verá al {_texto_escala(f)} desde el próximo inicio.\n\n"
            "Si reinicias ahora, DPI se cierra y se vuelve a abrir con las\n"
            "mismas imágenes y lo medido en ellas.")
        b_ahora = caja_msg.addButton("Reiniciar ahora", QMessageBox.ButtonRole.AcceptRole)
        caja_msg.addButton("Más tarde", QMessageBox.ButtonRole.RejectRole)
        caja_msg.exec()
        if caja_msg.clickedButton() is b_ahora:
            reiniciar(ventana)

    for f in ESCALAS:
        acc = QAction(_texto_escala(f), menu)
        acc.setCheckable(True)
        acc.setChecked(abs(f - guardada) < 1e-3)
        acc.triggered.connect(lambda _c=False, f=f: _elegir(f))
        grupo.addAction(acc)
        menu.addAction(acc)
    if os.environ.get("QT_SCALE_FACTOR") and not os.environ.get(_ENV_PROPIA):
        menu.addSeparator()
        aviso = menu.addAction("La escala de la terminal (QT_SCALE_FACTOR) manda")
        aviso.setEnabled(False)
    btn_escala.setMenu(menu)
    _rotular()
    lay.addWidget(btn_escala)
    return caja
