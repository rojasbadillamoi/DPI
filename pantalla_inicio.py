# -*- coding: utf-8 -*-
"""
pantalla_inicio.py — Pantalla de inicio de DPI.

El avance de la carga es el logo mismo: parte apagado y se enciende desde el
centro de la mira hacia afuera, anillo por anillo.

Solo importa PyQt6 y constantes, para aparecer antes de cargar lo pesado.
"""

import importlib
import os
import sys
import time

from PyQt6.QtCore import QEventLoop, QPointF, QRectF, Qt
from PyQt6.QtGui import (QColor, QFont, QFontMetricsF, QImage, QPainter,
                         QPainterPath, QPen, QPixmap)
from PyQt6.QtWidgets import QApplication, QWidget

from constantes import (APP_SIGLA, APP_SUITE, VERSION, _base_recursos,
                        pixmap_icono)

LOGO = "dpi_inicio.png"   # dpi_icon.png reducido a 720 px
ANCHO, ALTO = 400, 416
LADO = 360                # del logo
X_LOGO, Y_LOGO = 20, 6

# Geometría del logo, como fracción de su lado
_CENTRO = (0.5020, 0.4969)    # centro de la mira
_R_ANILLOS = 0.3805           # hasta dónde llegan los anillos
_R_INTERIOR = 0.4480          # todo lo que hay dentro del marco metálico

# Dónde queda cada anillo entre el centro y el borde de la madera
_ANILLOS = (0.039, 0.071, 0.095, 0.125, 0.164, 0.214, 0.259, 0.296, 0.327,
            0.370, 0.426, 0.476, 0.508, 0.536, 0.585, 0.630, 0.656, 0.689,
            0.714, 0.742, 0.771, 0.799, 0.839, 0.878, 0.911, 0.952, 1.0)

# Qué se carga: mensaje, módulo, cuántos módulos trae consigo y qué parte del
# tiempo toma. Las dos cifras se midieron en la 2.8.0 y solo reparten el
# avance: si con otra versión de una biblioteca cambian, el logo se enciende
# algo menos parejo y nada más.
_ETAPAS = (
    ("Cargando numpy", "numpy", 122, 0.08),
    ("Cargando OpenCV", "cv2", 1, 0.13),
    ("Cargando el motor de gráficos", "pyqtgraph", 296, 0.10),
    ("Cargando pandas", "pandas", 360, 0.16),
    ("Cargando la estadística", "scipy.stats", 567, 0.29),
    ("Cargando la co-datación", "modulo_codatacion", 52, 0.15),
    ("Cargando la medición", "modulo_medicion", 21, 0.09),
)

_ENTRE_CUADROS = 0.03   # segundos


class _Contador:
    """Avisa cada vez que Python busca un módulo; no encuentra ninguno."""

    def __init__(self, avisar):
        self._avisar = avisar

    def find_spec(self, _nombre, _ruta=None, _destino=None):
        self._avisar()
        return None


def _apagado(logo: QImage) -> QImage:
    """El logo en gris oscuro, con su misma transparencia."""
    gris = (logo.convertToFormat(QImage.Format.Format_Grayscale8)
            .convertToFormat(QImage.Format.Format_ARGB32_Premultiplied))
    p = QPainter(gris)
    p.fillRect(gris.rect(), QColor(0, 0, 0, 160))
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
    p.drawImage(0, 0, logo)
    p.end()
    return gris


def _fuente(px: int) -> QFont:
    f = QFont()
    f.setFamilies(["Ubuntu Sans", "Ubuntu", "Segoe UI", "Noto Sans",
                   "DejaVu Sans"])
    f.setPixelSize(px)
    return f


class PantallaInicio(QWidget):
    """Ventana sin marco con el logo.

    No es un QSplashScreen porque ese se queda un segundo entero esperando al
    mostrarse, y DPI tardaba ese segundo de más en abrir.
    """

    def __init__(self):
        super().__init__(None, Qt.WindowType.SplashScreen
                         | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(ANCHO, ALTO)
        pantalla = QApplication.primaryScreen()
        self._escala = pantalla.devicePixelRatio() if pantalla else 1.0
        if pantalla:
            self.move(pantalla.geometry().center() - self.rect().center())
        n = round(LADO * self._escala)
        logo = QPixmap(os.path.join(_base_recursos(), LOGO))
        if logo.isNull():
            logo = pixmap_icono(n)
        self._encendido = self._apagado = QPixmap()
        if not logo.isNull():
            img = logo.toImage().convertToFormat(
                QImage.Format.Format_ARGB32_Premultiplied).scaled(
                n, n, Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation)
            img.setDevicePixelRatio(1.0)
            self._encendido = QPixmap.fromImage(img)
            self._apagado = QPixmap.fromImage(_apagado(img))
            self._encendido.setDevicePixelRatio(self._escala)
            self._apagado.setDevicePixelRatio(self._escala)
        self._ultimo = 0.0
        self._cuadro = self._pintar(_ETAPAS[0][0], 0.0)

    def paintEvent(self, _evento):
        p = QPainter(self)
        p.drawPixmap(0, 0, self._cuadro)
        p.end()

    # ── Avance ────────────────────────────────────────────────────────────

    def avanzar(self, mensaje: str, fraccion: float, listo: bool = False):
        """Enciende el logo hasta `fraccion` de los anillos.

        Con 1.0 se enciende todo menos el marco, que queda para `listo`.
        """
        self._ultimo = time.monotonic()
        self._cuadro = self._pintar(mensaje, fraccion, listo)
        self.repaint()
        # Sin los clics ni las teclas, que no tienen a quién llegarle todavía
        QApplication.processEvents(
            QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)

    def cargar(self, etapas=_ETAPAS):
        """Importa los módulos de `etapas` mostrando el avance real."""
        total = sum(parte for *_, parte in etapas)
        hecho = 0.0
        for mensaje, modulo, esperados, parte in etapas:
            self.avanzar(mensaje, hecho / total)
            self._importar(mensaje, modulo, esperados, hecho / total,
                           parte / total)
            hecho += parte

    def _importar(self, mensaje, modulo, esperados, desde, parte):
        vistos = 0

        def contar():
            nonlocal vistos
            vistos += 1
            if time.monotonic() - self._ultimo >= _ENTRE_CUADROS:
                self.avanzar(mensaje,
                             desde + parte * min(vistos / esperados, 1.0))

        contador = _Contador(contar)
        sys.meta_path.insert(0, contador)
        try:
            importlib.import_module(modulo)
        finally:
            sys.meta_path.remove(contador)

    def terminar(self, ventana: QWidget):
        """Se cierra cuando `ventana` ya está en la pantalla."""
        limite = time.monotonic() + 1.0
        while time.monotonic() < limite:
            QApplication.processEvents()
            asa = ventana.windowHandle()
            if asa is not None and asa.isExposed():
                break
            time.sleep(0.005)
        self.close()

    # ── Dibujo ────────────────────────────────────────────────────────────

    def _pintar(self, mensaje: str, fraccion: float,
                listo: bool = False) -> QPixmap:
        e = self._escala
        pix = QPixmap(round(ANCHO * e), round(ALTO * e))
        pix.setDevicePixelRatio(e)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        p.drawPixmap(X_LOGO, Y_LOGO, self._encendido if listo else self._apagado)
        n = min(int(fraccion * len(_ANILLOS) + 1e-6), len(_ANILLOS))
        if n and not listo:
            centro = QPointF(X_LOGO + _CENTRO[0] * LADO, Y_LOGO + _CENTRO[1] * LADO)
            completo = n == len(_ANILLOS)
            radio = LADO * (_R_INTERIOR if completo
                            else _R_ANILLOS * _ANILLOS[n - 1])
            circulo = QPainterPath()
            circulo.addEllipse(centro, radio, radio)
            p.setClipPath(circulo)
            p.drawPixmap(X_LOGO, Y_LOGO, self._encendido)
            p.setClipping(False)
            if not completo:
                p.setPen(QPen(QColor(255, 180, 90, 230), 1.8))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(centro, radio, radio)

        # Mensaje, versión y suite
        pie = f"{APP_SIGLA} {VERSION}  ·  {APP_SUITE}"
        w = min(QFontMetricsF(_fuente(10)).horizontalAdvance(pie) + 32, ANCHO)
        caja = QRectF((ANCHO - w) / 2, ALTO - 42, w, 40)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(20, 18, 17, 225))
        p.drawRoundedRect(caja, 12, 12)
        for y, alto, px, color, texto in (
                (4, 18, 12, "#e9d9c8", mensaje), (21, 15, 10, "#a89683", pie)):
            p.setFont(_fuente(px))
            p.setPen(QColor(color))
            p.drawText(QRectF(caja.x(), caja.y() + y, w, alto),
                       Qt.AlignmentFlag.AlignCenter, texto)
        p.end()
        return pix
