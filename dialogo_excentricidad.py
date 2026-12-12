# -*- coding: utf-8 -*-
"""Ventana de excentricidad de una rodela escaneada.

El programa detecta el borde de la rodela y su centro; los dos se pueden
corregir arrastrando. La médula se toma del inicio de los radios medidos, si
los hay, o se marca con un clic. No hacen falta radios para la forma ni para
la posición de la médula: en una rodela escaneada el borde se ve solo, y en
especies como la queñoa no se puede medir más de uno o dos radios. Con dos
radios opuestos se agrega la serie anual.

Todo lo que se corrige queda guardado junto con la imagen.
"""
from __future__ import annotations

import csv
import os

import numpy as np
import pandas as pd
import pyqtgraph as pg
from PyQt6.QtCore import Qt, QPointF, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QImage, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import (
    QComboBox, QDialog, QFileDialog, QGraphicsEllipseItem, QGraphicsItem,
    QGraphicsPathItem, QGraphicsPixmapItem, QGraphicsScene, QGraphicsView,
    QHBoxLayout, QLabel, QMessageBox, QPushButton, QSplitter, QVBoxLayout,
    QWidget,
)

import estilos_graficos as _gr
import modulo_excentricidad as _exc

PUNTOS_BORDE = 48
LADO_VISTA = 1400      # la imagen se muestra reducida a este lado máximo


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
        f = 1.15 if ev.angleDelta().y() > 0 else 1 / 1.15
        self.scale(f, f)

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
        self.setWindowTitle("Excentricidad de la rodela")
        self.resize(1250, 820)
        self._img = img_bgr
        self._px_mm = float(px_por_mm) if px_por_mm else 1.0
        self._codigo = codigo or "rodela"
        self._carpeta = carpeta
        self._analisis_radios = _exc.analizar(caminos or {}, self._px_mm)
        self._radios = self._analisis_radios.get("radios", [])
        estado = dict(estado or {})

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

        self._manijas_borde: list[_Manija] = []
        self._centro = None
        self._centro_a_mano = False
        self._medula = None
        self._medula_origen = ""
        self._marcando_medula = False
        self._marcando_borde = False
        self._puntos_a_mano: list = []
        self._marcas_a_mano: list = []

        # ── Panel de resultados ───────────────────────────────────────
        self._lbl = QLabel()
        self._lbl.setWordWrap(True)
        self._lbl.setTextFormat(Qt.TextFormat.RichText)
        self._lbl.setAlignment(Qt.AlignmentFlag.AlignTop)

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

        derecha = QWidget()
        lay_d = QVBoxLayout(derecha)
        lay_d.addWidget(QLabel(
            "<b>Cómo se usa.</b> El borde verde y el centro azul los pone el "
            "programa; arrastra los puntos si no calzan, o marca el borde a mano "
            "si la detección no sirve. La médula (rojo) sale de los radios o se "
            "marca con un clic. La rueda acerca la imagen."))
        for b in (btn_borde, self._btn_borde_mano, btn_centro, self._btn_medula, btn_radios):
            lay_d.addWidget(b)
        lay_d.addWidget(self._lbl, 1)

        # Serie anual: solo con dos radios o más
        self._grafico = None
        self._combo_par = None
        if len(self._radios) >= 2:
            self._combo_par = QComboBox()
            n = len(self._radios)
            self._pares = [(i, j) for i in range(n) for j in range(i + 1, n)]
            for i, j in self._pares:
                dif = abs((self._radios[i]["angulo"] - self._radios[j]["angulo"] + 180) % 360 - 180)
                self._combo_par.addItem(f"{self._radios[i]['nombre']} – "
                                        f"{self._radios[j]['nombre']} ({dif:.0f}°)", (i, j))
            mejor, _ = _exc.radios_opuestos(self._radios)
            self._combo_par.setCurrentIndex(self._pares.index(mejor))
            self._combo_par.currentIndexChanged.connect(lambda _: self._dibujar_serie())
            lay_d.addWidget(QLabel("Serie anual con dos radios opuestos:"))
            lay_d.addWidget(self._combo_par)
            self._grafico = pg.PlotWidget(title="(a − b)/(a + b) año por año")
            self._grafico.addLegend()
            self._grafico.showGrid(x=True, y=True, alpha=0.3)
            self._grafico.setLabel("bottom", "Año")
            _gr.aplicar_a_pyqtgraph(self._grafico)
            lay_d.addWidget(self._grafico, 1)
        else:
            lay_d.addWidget(QLabel(
                "<span style='font-size:10px;'>Con dos radios opuestos guardados se "
                "agrega la serie anual (a − b)/(a + b) (Braam et al., 1987).</span>"))

        fila = QHBoxLayout()
        btn_exp = QPushButton("💾 Exportar resultados (.csv)")
        btn_exp.clicked.connect(self._exportar)
        btn_img = QPushButton("🖼 Guardar imagen con el contorno")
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
        split.setSizes([820, 430])
        lay = QVBoxLayout(self)
        lay.addWidget(split, 1)
        lay.addLayout(fila)

        # ── Estado inicial: lo guardado, o detectar ───────────────────
        borde = estado.get("borde")
        self._poner_borde(np.asarray(borde, float) if borde else self._detectar_borde())
        if estado.get("centro"):
            self._poner_centro(*estado["centro"], a_mano=True)
        if estado.get("medula"):
            self._poner_medula(*estado["medula"], origen=estado.get("medula_origen", "mano"))
        elif self._radios:
            self._medula_de_radios()
        self._vista.fitInView(self._escena.itemsBoundingRect(),
                              Qt.AspectRatioMode.KeepAspectRatio)
        self._actualizar()
        if self._grafico is not None:
            self._dibujar_serie()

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
        if self._marcando_medula or self._medula is None:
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
        if not self._manijas_borde:
            return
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
        if getattr(self, "_aviso_borde", ""):
            L.append(f"<span style='color:#c0392b;'>{self._aviso_borde}</span>")
        if r.get("forma") == "elipse":
            L.append(f"<b>Forma:</b> elipse de excentricidad <b>{r['excentricidad']:.2f}</b> "
                     f"(0 = círculo), razón de ejes {r['razon_ejes']:.2f}, ejes de "
                     f"{r['eje_mayor_mm']:.1f} × {r['eje_menor_mm']:.1f} mm.")
        if np.isfinite(r.get("diametro_max_mm", np.nan)):
            L.append(f"Diámetros por el centro: de {r['diametro_min_mm']:.1f} a "
                     f"{r['diametro_max_mm']:.1f} mm (razón "
                     f"{r['diametro_min_mm'] / r['diametro_max_mm']:.2f}).")
        L.append("<b>Centro:</b> " + ("corregido a mano." if self._centro_a_mano
                                     else "automático, el centroide del contorno."))
        if np.isfinite(r.get("medula_relativa", np.nan)):
            L.append(f"<b>Médula:</b> a <b>{r['medula_relativa']:.2f}</b> del camino del "
                     f"centro al borde (0 = centrada, 1 = en el borde), a "
                     f"{r['medula_mm']:.1f} mm del centro, hacia los "
                     f"{r['medula_angulo']:.0f}° (0° a la derecha, en sentido "
                     f"antihorario). Origen: {self._medula_origen}.")
        else:
            L.append("<b>Médula:</b> falta marcarla. Activa «Marcar la médula» y haz "
                     "clic sobre ella.")
        if self._analisis_radios.get("dispersion_medula_mm", 0) > _exc.DISPERSION_MEDULA_MM:
            L.append(f"<span style='color:#c0392b;'>Los radios no parten del mismo punto "
                     f"(se separan hasta {self._analisis_radios['dispersion_medula_mm']:.1f} "
                     f"mm): revisa la médula.</span>")
        self._lbl.setText("<br><br>".join(L))

    def _dibujar_serie(self):
        if self._grafico is None:
            return
        self._grafico.clear()
        i, j = self._combo_par.currentData()
        par = _exc.indice_par(self._radios[i], self._radios[j])
        if par.empty:
            return
        x = par.index.to_numpy(dtype=float)
        self._grafico.plot(x, par["anual"].to_numpy(dtype=float),
                           pen=pg.mkPen("#7f8c8d", width=1),
                           name=f"anual, {self._radios[i]['nombre']} − {self._radios[j]['nombre']}")
        self._grafico.plot(x, par["acumulado"].to_numpy(dtype=float),
                           pen=pg.mkPen("#27ae60", width=2, style=Qt.PenStyle.DashLine),
                           name="acumulado")
        self._grafico.addItem(pg.InfiniteLine(pos=0, angle=0, pen=pg.mkPen("#999", width=1)))

    # ------------------------------------------------------------------
    # Guardar
    # ------------------------------------------------------------------
    def estado(self) -> dict:
        """Lo corregido, en px de la imagen completa, para guardarlo."""
        e = {"borde": self._borde_px().round(1).tolist()}
        if self._centro_a_mano and self._centro is not None:
            e["centro"] = [self._centro.pos().x() / self._f, self._centro.pos().y() / self._f]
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
        r = self.resultados()
        campos = [("codigo", self._codigo),
                  ("excentricidad_forma", r.get("excentricidad")),
                  ("razon_ejes", r.get("razon_ejes")),
                  ("eje_mayor_mm", r.get("eje_mayor_mm")),
                  ("eje_menor_mm", r.get("eje_menor_mm")),
                  ("diametro_max_mm", r.get("diametro_max_mm")),
                  ("diametro_min_mm", r.get("diametro_min_mm")),
                  ("medula_relativa", r.get("medula_relativa")),
                  ("medula_mm", r.get("medula_mm")),
                  ("medula_angulo", r.get("medula_angulo")),
                  ("centro", "a mano" if self._centro_a_mano else "centroide"),
                  ("medula_origen", self._medula_origen or "sin marcar")]
        with open(ruta, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow([c for c, _ in campos])
            w.writerow([("" if v is None or (isinstance(v, float) and not np.isfinite(v))
                         else (round(v, 4) if isinstance(v, (float, np.floating)) else v))
                        for _, v in campos])
        if self._combo_par is not None:
            i, j = self._combo_par.currentData()
            par = _exc.indice_par(self._radios[i], self._radios[j])
            par.index.name = "anio"
            par.round(4).to_csv(ruta[:-4] + "_anual.csv")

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
