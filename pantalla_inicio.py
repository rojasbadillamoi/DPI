# -*- coding: utf-8 -*-
"""
pantalla_inicio.py — Pantalla de inicio de DPI.

El avance de la carga se ve en el marco del logo: cien marcas, como la escala
de la mira, que se encienden en el sentido del reloj. Cada una es un 1 %.

Solo importa PyQt6 y constantes, para aparecer antes de cargar lo pesado.
"""

import importlib
import math
import os
import sys
import time

from PyQt6.QtCore import QEventLoop, QLineF, QPointF, QRectF, Qt
from PyQt6.QtGui import (QColor, QFont, QFontMetricsF, QPainter, QPen,
                         QPixmap)
from PyQt6.QtWidgets import QApplication, QWidget

from constantes import (APP_SIGLA, APP_SUITE, VERSION, _base_recursos,
                        pixmap_icono)

LOGO = "dpi_inicio.png"   # dpi_icon.png reducido a 720 px
ANCHO, ALTO = 400, 428
LADO = 360                # del logo
X_LOGO, Y_LOGO = 20, 6

# Geometría del logo, como fracción de su lado
_CENTRO = (0.5028, 0.5020)
_R_MARCO = (0.4480, 0.4849)   # borde interior y exterior del marco metálico

# Qué se carga: mensaje, módulo, cuántos módulos trae consigo y qué parte del
# tiempo toma. Las dos cifras se midieron en la 2.8.0 y solo reparten el
# avance: si con otra versión de una biblioteca cambian, las marcas se
# encienden algo menos parejo y nada más.
_ETAPAS = (
    ("Cargando numpy", "numpy", 122, 0.06),
    ("Cargando OpenCV", "cv2", 1, 0.09),
    ("Cargando el motor de gráficos", "pyqtgraph", 296, 0.08),
    ("Cargando pandas", "pandas", 360, 0.11),
    ("Cargando la estadística", "scipy.stats", 567, 0.21),
    ("Cargando la co-datación", "modulo_codatacion", 52, 0.11),
    ("Cargando la medición", "modulo_medicion", 21, 0.07),
)   # el resto, hasta 1, es armar la ventana

_ENTRE_CUADROS = 0.03   # segundos


class _Contador:
    """Avisa cada vez que Python busca un módulo; no encuentra ninguno."""

    def __init__(self, avisar):
        self._avisar = avisar

    def find_spec(self, _nombre, _ruta=None, _destino=None):
        self._avisar()
        return None


def _fuente(px: int, negrita: bool = False) -> QFont:
    f = QFont()
    f.setFamilies(["Ubuntu Sans", "Ubuntu", "Segoe UI", "Noto Sans",
                   "DejaVu Sans"])
    f.setPixelSize(px)
    f.setBold(negrita)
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
        if not logo.isNull():
            logo = logo.scaled(n, n, Qt.AspectRatioMode.IgnoreAspectRatio,
                               Qt.TransformationMode.SmoothTransformation)
            logo.setDevicePixelRatio(self._escala)
        self._logo = logo
        self._ultimo = 0.0
        self._cuadro = self._pintar(_ETAPAS[0][0], 0.0)

    def paintEvent(self, _evento):
        p = QPainter(self)
        p.drawPixmap(0, 0, self._cuadro)
        p.end()

    # ── Avance ────────────────────────────────────────────────────────────

    def avanzar(self, mensaje: str, fraccion: float):
        self._ultimo = time.monotonic()
        self._cuadro = self._pintar(mensaje, fraccion)
        self.repaint()
        # Sin atender eventos, en Wayland el dibujo no llega a la pantalla.
        # Los clics y las teclas no: todavía no tienen a quién llegarle.
        QApplication.processEvents(
            QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)

    def cargar(self, etapas=_ETAPAS):
        """Importa los módulos de `etapas` mostrando el avance real."""
        hecho = 0.0
        for mensaje, modulo, esperados, parte in etapas:
            self.avanzar(mensaje, hecho)
            self._importar(mensaje, modulo, esperados, hecho, parte)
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

    def armando_ventana(self, parte: float):
        """Avance (0 a 1) de la ventana principal mientras se arma."""
        desde = sum(etapa[3] for etapa in _ETAPAS)
        self.avanzar("Listo" if parte >= 1 else "Preparando la ventana",
                     desde + (1 - desde) * parte)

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

    def _pintar(self, mensaje: str, fraccion: float) -> QPixmap:
        # Hacia abajo, para que el 100 % salga solo al final
        porcentaje = min(max(int(fraccion * 100 + 1e-6), 0), 100)
        e = self._escala
        pix = QPixmap(round(ANCHO * e), round(ALTO * e))
        pix.setDevicePixelRatio(e)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.drawPixmap(X_LOGO, Y_LOGO, self._logo)
        self._pintar_marcas(p, porcentaje)
        self._pintar_pie(p, mensaje, porcentaje)
        p.end()
        return pix

    @staticmethod
    def _pintar_marcas(p: QPainter, encendidas: int):
        """Cien marcas en el marco, desde arriba y en el sentido del reloj.

        Las de 10 en 10 son más largas y las de 5 en 5, intermedias.
        """
        cx, cy = X_LOGO + _CENTRO[0] * LADO, Y_LOGO + _CENTRO[1] * LADO
        r_int, r_ext = (r * LADO for r in _R_MARCO)
        redondo = Qt.PenCapStyle.RoundCap
        for i in range(100):
            corta = 0.0 if i % 10 == 0 else 2.2 if i % 5 == 0 else 4.2
            a = 2 * math.pi * i / 100
            sen, cos = math.sin(a), math.cos(a)
            r0, r1 = r_int + 2 + corta, r_ext - 3
            linea = QLineF(QPointF(cx + r0 * sen, cy - r0 * cos),
                           QPointF(cx + r1 * sen, cy - r1 * cos))
            grosor = 3.0 if i % 10 == 0 else 2.1
            if i < encendidas:
                # Un borde oscuro, para que se lean donde el metal brilla
                p.setPen(QPen(QColor(0, 0, 0, 110), grosor + 1.6,
                              Qt.PenStyle.SolidLine, redondo))
                p.drawLine(linea)
                color = QColor("#FFB45A")
            else:
                color = QColor(0, 0, 0, 150)
            p.setPen(QPen(color, grosor, Qt.PenStyle.SolidLine, redondo))
            p.drawLine(linea)

    @staticmethod
    def _pintar_pie(p: QPainter, mensaje: str, porcentaje: int):
        """Porcentaje, qué se está cargando, versión y suite."""
        pie, px = f"{APP_SIGLA} {VERSION}  ·  {APP_SUITE}", 10
        x_texto, margen = 90, 16
        while px > 7 and (QFontMetricsF(_fuente(px)).horizontalAdvance(pie)
                          > ANCHO - x_texto - margen):
            px -= 1
        w = (x_texto + margen
             + QFontMetricsF(_fuente(px)).horizontalAdvance(pie))
        caja = QRectF((ANCHO - w) / 2, ALTO - 50, w, 48)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(20, 18, 17, 232))
        p.drawRoundedRect(caja, 12, 12)
        izquierda = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        for x, y, ancho, alto, fuente, color, lado, texto in (
                (6, 0, x_texto - 10, 48, _fuente(23, True), "#FFB45A",
                 Qt.AlignmentFlag.AlignCenter, f"{porcentaje} %"),
                (x_texto, 7, w - x_texto, 18, _fuente(13), "#f0e3d5",
                 izquierda, mensaje),
                (x_texto, 26, w - x_texto, 15, _fuente(px), "#a89683",
                 izquierda, pie)):
            p.setFont(fuente)
            p.setPen(QColor(color))
            p.drawText(QRectF(caja.x() + x, caja.y() + y, ancho, alto),
                       lado, texto)
