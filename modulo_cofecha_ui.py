"""
MoiCedrus — DPI · Pestaña COFECHA
=================================

Interfaz para correr el control de calidad de cofechado sobre una colección
completa de series y obtener el informe en formato .OUT.

A diferencia de la pestaña de Co-Datación —que trabaja de a una serie contra
una cronología— acá se carga la colección entera. Eso permite construir el
maestro excluyendo cada serie (leave-one-out), que es lo que hace COFECHA y
lo que da correlaciones comparables con las suyas.
"""

from __future__ import annotations

import os

import pandas as pd

from PyQt6.QtCore import Qt, QThread, QTimer, pyqtSignal, QSettings, QEvent
from PyQt6.QtGui import QColor, QFont, QKeySequence, QPainter, QPen, QShortcut
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QListWidget,
    QListWidgetItem, QSpinBox, QCheckBox, QComboBox, QPlainTextEdit,
    QFileDialog, QMessageBox, QGroupBox, QFormLayout, QSplitter,
    QApplication, QAbstractItemView, QProgressBar,
)

import modulo_cofecha as _cof
import modulo_cofecha_salida as _sal
import modulo_interfaz as _ui
from constantes import EXTENSIONES_SERIES
from estilos import SECUNDARIO_QSS, color_secundario
from modulo_codatacion import (
    leer_tucson_multi, leer_tabular, leer_columna_multi_hojas,
    RIGIDEZ_SPLINE_DEFECTO, _es_planilla,
)


class _HiloAnalisis(QThread):
    """Corre el análisis fuera del hilo de la interfaz.

    Con colecciones grandes el cálculo dura varios segundos y, si se ejecuta
    en el hilo principal, el sistema operativo marca la ventana como «no
    responde» aunque el trabajo avance. Acá se ejecuta aparte y se informa el
    progreso, de modo que la ventana sigue viva y se puede cancelar.
    """

    avance = pyqtSignal(float, str)
    terminado = pyqtSignal(object)
    fallado = pyqtSignal(str)

    def __init__(self, series, opciones, parent=None):
        super().__init__(parent)
        self._series = series
        self._opciones = opciones
        self._cancelar = False

    def cancelar(self):
        self._cancelar = True

    def run(self):
        try:
            res = _cof.analizar_coleccion(
                self._series,
                progreso=lambda f, t: self.avance.emit(f, t),
                cancelado=lambda: self._cancelar,
                **self._opciones)
            self.terminado.emit(res)
        except InterruptedError:
            self.fallado.emit("Análisis cancelado.")
        except Exception as e:
            import traceback
            self.fallado.emit(f"{e}\n\n{traceback.format_exc()}")


# Tamaño de la letra del informe, en puntos. 9 es el «100 %».
TAM_FUENTE_INFORME = 9
TAM_FUENTE_MIN = 5
TAM_FUENTE_MAX = 28


def archivos_de_series(rutas) -> tuple[list[str], list[str]]:
    """(los que se pueden cargar, los que no) entre `rutas`.

    De una carpeta se toman los archivos de series que tiene directamente
    dentro; lo demás que haya ahí no se informa, porque nadie lo eligió.
    """
    sirven, no_sirven = [], []
    for ruta in rutas:
        if os.path.isdir(ruta):
            dentro = [os.path.join(ruta, n) for n in sorted(os.listdir(ruta))
                      if n.lower().endswith(EXTENSIONES_SERIES) and n[0] not in ".~"]
            dentro = [r for r in dentro if os.path.isfile(r)]
            (sirven.extend(dentro) if dentro else no_sirven.append(ruta))
        elif ruta.lower().endswith(EXTENSIONES_SERIES):
            sirven.append(ruta)
        else:
            no_sirven.append(ruta)
    return list(dict.fromkeys(sirven)), no_sirven


class _ListaSeries(QListWidget):
    """La lista de series; vacía, dice que se pueden arrastrar archivos."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._soltar = False

    def esperar_archivos(self, si: bool):
        """Se marca mientras hay archivos arrastrándose sobre la pestaña."""
        self._soltar = si
        self.viewport().update()

    def paintEvent(self, ev):
        super().paintEvent(ev)
        if self.count() and not self._soltar:
            return
        p = QPainter(self.viewport())
        r = self.viewport().rect().adjusted(6, 6, -6, -6)
        if self._soltar:
            fondo = self.palette().base().color()
            fondo.setAlpha(225)
            p.fillRect(self.viewport().rect(), fondo)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(QPen(QColor("#FF8C00"), 2, Qt.PenStyle.DashLine))
            p.drawRoundedRect(r, 6, 6)
            texto = "Suelta para agregar las series"
        else:
            p.setPen(QColor(color_secundario()))
            texto = ("Arrastra aquí tus mediciones\n(.rwl, .txt, .csv, .xlsx…)\n"
                     "o la carpeta que las tiene")
        p.drawText(r.adjusted(8, 8, -8, -8), Qt.AlignmentFlag.AlignCenter
                   | Qt.TextFlag.TextWordWrap, texto)
        p.end()


class PestanaCofecha(QWidget):
    """Pestaña de análisis de cofechado de una colección completa."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.series: dict[str, pd.Series] = {}
        self._resultado = None
        self._informe = ""
        self._hilo = None
        # Firma de las opciones con las que se calculó `_resultado`. Sirve
        # para no recalcular cuando lo único que cambia es qué partes
        # imprimir: eso es formato, no análisis.
        self._firma_resultado = None
        self._firma_corrida = None   # la del análisis que está corriendo
        # Archivos cargados: COFECHA los imprime en la portada como "File of
        # DATED series", y era lo que DPI no mostraba.
        self._archivos: list[str] = []
        self._construir_ui()
        self.setAcceptDrops(True)

    # ------------------------------------------------------------------
    # Interfaz
    # ------------------------------------------------------------------
    def _construir_ui(self):
        layout = QVBoxLayout(self)

        self._lbl_cabecera = QLabel()
        self._lbl_cabecera.setWordWrap(True)
        self._pintar_cabecera()
        layout.addWidget(self._lbl_cabecera)

        split = QSplitter(Qt.Orientation.Horizontal)

        # ── Panel izquierdo: series y opciones ──────────────────────
        izq = QWidget()
        lay_izq = QVBoxLayout(izq)
        _ui.textos_enteros(izq)
        lay_izq.setContentsMargins(0, 0, 0, 0)

        fila_carga = QHBoxLayout()
        btn_cargar = QPushButton("📂 Cargar series…")
        btn_cargar.setToolTip(
            "Acepta .rwl y .txt en formato Tucson (con varias series en un\n"
            "mismo archivo), .csv, .tsv, .xlsx y .ods (LibreOffice).\n\n"
            "También puedes arrastrar los archivos, o la carpeta que los\n"
            "tiene, hasta cualquier parte de esta pestaña.")
        btn_cargar.clicked.connect(self.cargar_series)
        fila_carga.addWidget(btn_cargar)
        btn_quitar = QPushButton("🗑 Quitar")
        btn_quitar.clicked.connect(self.quitar_seleccionadas)
        fila_carga.addWidget(btn_quitar)
        lay_izq.addLayout(fila_carga)

        self.lista = _ListaSeries()
        self.lista.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection)
        lay_izq.addWidget(self.lista, 1)

        self.lbl_resumen = QLabel("Sin series cargadas.")
        self.lbl_resumen.setWordWrap(True)
        self.lbl_resumen.setStyleSheet(f"color:{SECUNDARIO_QSS}; font-size:11px;")
        lay_izq.addWidget(self.lbl_resumen)

        # Opciones equivalentes a las de COFECHA
        caja = QGroupBox("Opciones de la corrida")
        form = QFormLayout(caja)

        self.spin_spline = QSpinBox()
        self.spin_spline.setRange(5, 500)
        self.spin_spline.setValue(RIGIDEZ_SPLINE_DEFECTO)
        self.spin_spline.setToolTip(
            "Spline cúbico de suavizado: longitud de onda con 50% de\n"
            "respuesta. Quita la tendencia de crecimiento por edad.")
        form.addRow("Spline (años):", self.spin_spline)

        self.spin_segmento = QSpinBox()
        self.spin_segmento.setRange(10, 200)
        self.spin_segmento.setValue(50)
        self.spin_segmento.setSingleStep(10)
        form.addRow("Largo del segmento:", self.spin_segmento)

        self.spin_avance = QSpinBox()
        self.spin_avance.setRange(5, 100)
        self.spin_avance.setValue(25)
        self.spin_avance.setSingleStep(5)
        self.spin_avance.setToolTip(
            "Cuántos años avanza cada segmento respecto al anterior.\n"
            "Lo habitual es la mitad del largo del segmento.")
        form.addRow("Avance:", self.spin_avance)
        self.spin_segmento.valueChanged.connect(
            lambda v: self.spin_avance.setValue(max(5, v // 2)))
        # El largo se recuerda: el informe de co-datación lo usa para su
        # alarma por segmentos (ver `_largo_segmento_cofecha`).
        try:
            _l = QSettings("MoiCedrus", "DPI").value(
                "cofecha/largo_segmento", 50, type=int)
            if 10 <= int(_l) <= 200 and int(_l) != 50:
                self.spin_segmento.setValue(int(_l))
        except Exception:
            pass
        self.spin_segmento.valueChanged.connect(
            lambda v: QSettings("MoiCedrus", "DPI").setValue(
                "cofecha/largo_segmento", int(v)))

        self.chk_log = QCheckBox("Transformar a logaritmos")
        self.chk_log.setChecked(True)
        form.addRow("", self.chk_log)

        self.chk_ar = QCheckBox("Aplicar modelo autorregresivo")
        self.chk_ar.setChecked(True)
        self.chk_ar.setToolTip(
            "Quita la autocorrelación de cada serie. El orden se elige\n"
            "automáticamente por AICc, como hace COFECHA.")
        form.addRow("", self.chk_ar)

        self.combo_conf = QComboBox()
        self.combo_conf.addItem("99%", 0.01)
        self.combo_conf.addItem("95%", 0.05)
        form.addRow("Nivel de confianza:", self.combo_conf)

        self.input_partes = QComboBox()
        self.input_partes.addItem("Todas las partes (1234567)", "1234567")
        self.input_partes.addItem("Solo problemas (Parte 6)", "6")
        self.input_partes.addItem("Problemas + estadísticos (6,7)", "67")
        self.input_partes.addItem("Segmentos + problemas (5,6)", "56")
        self.input_partes.currentIndexChanged.connect(self._reformatear)
        form.addRow("Partes a imprimir:", self.input_partes)

        self.chk_robusto = QCheckBox("Maestra biweight robusta")
        self.chk_robusto.setChecked(False)
        self.chk_robusto.setToolTip(
            "Por defecto la maestra es la MEDIA ARITMÉTICA de las series\n"
            "estandarizadas, que es lo que hace COFECHA.\n\n"
            "La media biweight resiste mejor una serie aberrante, pero no es\n"
            "el comportamiento de COFECHA y obliga a recalcular la maestra\n"
            "para cada serie, así que es bastante más lenta en colecciones\n"
            "grandes.")
        form.addRow("", self.chk_robusto)

        lay_izq.addWidget(caja)

        self.btn_correr = QPushButton("▶  Analizar colección")
        self.btn_correr.setStyleSheet(
            "background-color:#5cb85c; color:white; font-weight:bold; padding:6px;")
        self.btn_correr.clicked.connect(self.analizar)
        lay_izq.addWidget(self.btn_correr)

        # Cambiar el largo del segmento, el avance, el spline o cualquier otra
        # opción invalida el resultado guardado: antes había que acordarse de
        # volver a pulsar «Correr» y el informe seguía mostrando las cifras
        # del análisis anterior, sin ninguna señal de que estaba desactualizado.
        for w in (self.spin_segmento, self.spin_avance, self.spin_spline):
            w.valueChanged.connect(self._parametros_cambiaron)
        for w in (self.chk_log, self.chk_ar, self.chk_robusto):
            w.toggled.connect(self._parametros_cambiaron)
        self.combo_conf.currentIndexChanged.connect(self._parametros_cambiaron)

        self.barra = QProgressBar()
        self.barra.setRange(0, 100)
        self.barra.setVisible(False)
        lay_izq.addWidget(self.barra)

        self.btn_nuevo = QPushButton("🗑  Nuevo análisis")
        self.btn_nuevo.setToolTip(
            "Descarta las series cargadas, el resultado y el informe,\n"
            "y deja la pestaña en blanco para empezar con otro conjunto.")
        self.btn_nuevo.clicked.connect(self.nuevo_analisis)
        lay_izq.addWidget(self.btn_nuevo)

        self.btn_cancelar = QPushButton("Cancelar")
        self.btn_cancelar.setVisible(False)
        self.btn_cancelar.clicked.connect(self._cancelar)
        lay_izq.addWidget(self.btn_cancelar)

        split.addWidget(izq)

        # ── Panel derecho: informe ──────────────────────────────────
        der = QWidget()
        lay_der = QVBoxLayout(der)
        _ui.textos_enteros(der)
        lay_der.setContentsMargins(0, 0, 0, 0)

        self.texto = QPlainTextEdit()
        self.texto.setReadOnly(True)
        self.texto.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        # Tipografía monoespaciada: el informe es de ancho fijo y con
        # cualquier otra fuente las columnas se desalinean.
        fuente = QFont("Monospace")
        fuente.setStyleHint(QFont.StyleHint.TypeWriter)
        self.texto.setFont(fuente)
        self.texto.setPlaceholderText(
            "Carga las series, o arrastra los archivos hasta esta pestaña, y "
            "pulsa «Analizar colección».\n\n"
            "El informe aparecerá acá con el formato de COFECHA.")
        lay_der.addWidget(self.texto, 1)

        fila_exp = QHBoxLayout()
        # Zoom del informe. Son 130 columnas de ancho fijo: en una pantalla
        # chica no caben sin achicar la letra, y para leer una parte en
        # detalle hace falta agrandarla. Se cambia el tamaño de la fuente y no
        # se escala la vista, así que las columnas siguen alineadas.
        fila_exp.addWidget(QLabel("Zoom:"))
        btn_menos = QPushButton("A−")
        btn_menos.setToolTip("Achicar la letra del informe (Ctrl+−)")
        btn_menos.clicked.connect(lambda: self._cambiar_zoom(-1))
        btn_mas = QPushButton("A+")
        btn_mas.setToolTip("Agrandar la letra del informe (Ctrl++)")
        btn_mas.clicked.connect(lambda: self._cambiar_zoom(+1))
        btn_normal = QPushButton("100 %")
        btn_normal.setToolTip("Volver al tamaño normal (Ctrl+0)")
        btn_normal.clicked.connect(lambda: self._fijar_zoom(TAM_FUENTE_INFORME))
        for _b in (btn_menos, btn_mas, btn_normal):
            _b.setMaximumWidth(60)
            fila_exp.addWidget(_b)
        self.lbl_zoom = QLabel()
        fila_exp.addWidget(self.lbl_zoom)
        for _tecla, _paso in (("Ctrl++", +1), ("Ctrl+=", +1), ("Ctrl+-", -1)):
            QShortcut(QKeySequence(_tecla), self).activated.connect(
                lambda p=_paso: self._cambiar_zoom(p))
        QShortcut(QKeySequence("Ctrl+0"), self).activated.connect(
            lambda: self._fijar_zoom(TAM_FUENTE_INFORME))
        # Ctrl+rueda ya hacía zoom en un texto de solo lectura, pero por su
        # cuenta: no quedaba guardado ni se veía el porcentaje. Se intercepta
        # para que pase por el mismo camino que los botones.
        self.texto.viewport().installEventFilter(self)
        # Los archivos que se arrastran son para la pestaña: sin esto, los
        # campos de texto se quedaban con la ruta escrita.
        for w in (self.texto, self.texto.viewport(),
                  *(x.lineEdit() for x in izq.findChildren(QSpinBox))):
            w.setAcceptDrops(False)
        fila_exp.addStretch()
        self.btn_exportar = QPushButton("💾 Exportar informe (.OUT)")
        self.btn_exportar.clicked.connect(self.exportar)
        self.btn_exportar.setEnabled(False)
        fila_exp.addWidget(self.btn_exportar)
        self.btn_copiar = QPushButton("📋 Copiar")
        self.btn_copiar.clicked.connect(self.copiar)
        self.btn_copiar.setEnabled(False)
        fila_exp.addWidget(self.btn_copiar)
        lay_der.addLayout(fila_exp)

        self._fijar_zoom(self._ajustes().value(
            "cofecha/tam_fuente", TAM_FUENTE_INFORME, type=int))

        split.addWidget(der)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setSizes([330, 900])
        layout.addWidget(split, 1)

    # ------------------------------------------------------------------
    # Tema
    # ------------------------------------------------------------------
    def _pintar_cabecera(self):
        """Arma el texto de la cabecera con el gris del tema activo.

        El color va dentro del HTML y no en la hoja de estilos porque solo
        aplica a la segunda mitad de la frase. Eso obliga a rearmarlo a mano:
        Qt resuelve los colores del texto enriquecido una sola vez, al
        interpretarlo, así que un cambio de tema no los actualiza solo.
        """
        self._lbl_cabecera.setText(
            "<b>Análisis de cofechado de la colección</b> — "
            f"<span style='color:{color_secundario()};'>carga todas las series "
            "juntas; el maestro se recalcula excluyendo cada serie "
            "(leave-one-out), como en COFECHA.</span>")

    # ------------------------------------------------------------------
    # Zoom del informe
    # ------------------------------------------------------------------
    def _fijar_zoom(self, puntos: int):
        puntos = max(TAM_FUENTE_MIN, min(TAM_FUENTE_MAX, int(puntos)))
        fuente = self.texto.font()
        fuente.setPointSize(puntos)
        self.texto.setFont(fuente)
        self.lbl_zoom.setText(f"{round(100 * puntos / TAM_FUENTE_INFORME)} %")
        self._ajustes().setValue("cofecha/tam_fuente", puntos)

    def _cambiar_zoom(self, pasos: int):
        self._fijar_zoom(self.texto.font().pointSize() + pasos)

    def eventFilter(self, obj, event):
        if (obj is self.texto.viewport()
                and event.type() == QEvent.Type.Wheel
                and event.modifiers() & Qt.KeyboardModifier.ControlModifier):
            # Un punto de letra por clic de rueda. Con el touchpad, cada
            # evento chico contaba como un punto y la letra se disparaba.
            if not hasattr(self, "_pasos_rueda"):
                from modulo_interfaz import PasosRueda
                self._pasos_rueda = PasosRueda()
            pasos = self._pasos_rueda.pasos(event)
            if pasos:
                self._cambiar_zoom(pasos)
            return True
        return super().eventFilter(obj, event)

    def changeEvent(self, event):
        """Repinta lo que lleva color incrustado cuando cambia el tema."""
        super().changeEvent(event)
        if event.type() in (QEvent.Type.PaletteChange,
                            QEvent.Type.ApplicationPaletteChange):
            self._pintar_cabecera()

    # ------------------------------------------------------------------
    # Carga de series
    # ------------------------------------------------------------------
    # ------------------------------------------------------------------
    # Memoria de la última carpeta usada
    # ------------------------------------------------------------------
    def _ajustes(self) -> QSettings:
        return QSettings("MoiCedrus", "DPI")

    def _ultima_carpeta(self, clave: str = "cofecha/carpeta") -> str:
        ruta = self._ajustes().value(clave, "", type=str)
        return ruta if ruta and os.path.isdir(ruta) else ""

    def _recordar_carpeta(self, ruta: str, clave: str = "cofecha/carpeta"):
        """Guarda la carpeta del archivo para la próxima vez.

        Antes el diálogo abría siempre en el directorio por omisión y había
        que volver a navegar hasta la carpeta de trabajo en cada sesión.
        """
        if not ruta:
            return
        carpeta = ruta if os.path.isdir(ruta) else os.path.dirname(ruta)
        if carpeta and os.path.isdir(carpeta):
            self._ajustes().setValue(clave, carpeta)

    def cargar_series(self):
        filtro = " ".join(f"*{e}" for e in EXTENSIONES_SERIES)
        rutas, _ = QFileDialog.getOpenFileNames(
            self, "Cargar series de la colección", self._ultima_carpeta(),
            f"Series compatibles ({filtro});;Todos (*.*)",
            options=QFileDialog.Option.DontUseNativeDialog)
        if rutas:
            self.agregar_archivos(rutas)

    @staticmethod
    def _rutas_arrastradas(ev) -> list[str]:
        rutas = [u.toLocalFile() for u in ev.mimeData().urls()]
        return [r for r in rutas if r]

    def dragEnterEvent(self, ev):
        # Las carpetas se aceptan sin mirar qué tienen: puede tardar, y este
        # aviso llega con el mouse todavía en movimiento.
        if any(os.path.isdir(r) or r.lower().endswith(EXTENSIONES_SERIES)
               for r in self._rutas_arrastradas(ev)):
            self.lista.esperar_archivos(True)
            self._aceptar_copia(ev)
        else:
            ev.ignore()

    def dragMoveEvent(self, ev):
        self._aceptar_copia(ev)

    @staticmethod
    def _aceptar_copia(ev):
        """Los archivos solo se leen: que el origen no crea que se movieron."""
        if ev.possibleActions() & Qt.DropAction.CopyAction:
            ev.setDropAction(Qt.DropAction.CopyAction)
            ev.accept()
        else:
            ev.acceptProposedAction()

    def dragLeaveEvent(self, ev):
        self.lista.esperar_archivos(False)
        super().dragLeaveEvent(ev)

    def dropEvent(self, ev):
        self.lista.esperar_archivos(False)
        rutas = self._rutas_arrastradas(ev)
        self._aceptar_copia(ev)
        # Después de responder: si no, el administrador de archivos queda
        # esperando mientras se leen o hay un aviso abierto.
        QTimer.singleShot(0, lambda: self.agregar_archivos(
            *archivos_de_series(rutas)))

    def agregar_archivos(self, rutas: list[str], no_sirven: list[str] = ()):
        """Suma a la colección las series de `rutas`, elegidas con el botón o
        arrastradas. Las que ya estaban se actualizan con lo que diga el
        archivo. Si ya había un informe, se vuelve a analizar."""
        nuevas, cambiadas, iguales = [], [], []
        problemas = [f"{os.path.basename(r.rstrip('/'))}: "
                     + ("no tiene archivos de series" if os.path.isdir(r)
                        else "no es un archivo de series") for r in no_sirven]
        origen: dict[str, str] = {}
        if rutas:
            self._recordar_carpeta(rutas[0])
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            for ruta in rutas:
                archivo = os.path.basename(ruta)
                try:
                    leidas = self._leer_archivo(ruta)
                except OSError as e:
                    problemas.append(f"{archivo}: no se pudo abrir "
                                     f"({e.strerror or e})")
                    continue
                except Exception:
                    # El detalle viene del lector, en inglés y sobre columnas
                    # y separadores: no ayuda a saber qué hacer.
                    problemas.append(
                        f"{archivo}: no se reconocen mediciones adentro")
                    continue
                if archivo not in self._archivos:
                    self._archivos.append(archivo)
                for nombre, s in leidas.items():
                    previa = self.series.get(nombre)
                    if previa is not None and previa.equals(s):
                        if nombre not in origen:
                            iguales.append(nombre)
                    elif nombre in origen:
                        a, b = origen[nombre], ruta
                        if os.path.basename(a) == archivo:
                            a, b = (os.path.join(os.path.basename(
                                os.path.dirname(r)), archivo) for r in (a, b))
                        else:
                            a, b = os.path.basename(a), archivo
                        problemas.append(
                            f"{nombre}: está en {a} y en {b} con otros "
                            f"valores; quedó la de {b}")
                        if nombre in iguales:
                            iguales.remove(nombre)
                            cambiadas.append(nombre)
                    elif previa is not None:
                        cambiadas.append(nombre)
                    else:
                        nuevas.append(nombre)
                    origen[nombre] = ruta
                    self.series[nombre] = s
        finally:
            QApplication.restoreOverrideCursor()

        self._refrescar_lista()
        partes = []
        if nuevas:
            partes.append(f"{len(nuevas)} " + ("nueva" if len(nuevas) == 1
                                               else "nuevas"))
        if cambiadas:
            partes.append(
                f"{len(cambiadas)} " + ("actualizada" if len(cambiadas) == 1
                                        else "actualizadas")
                + " (" + ", ".join(cambiadas[:4])
                + ("…" if len(cambiadas) > 4 else "") + ")")
        if iguales:
            partes.append(f"{len(iguales)} ya " + ("estaba" if len(iguales) == 1
                                                   else "estaban"))
        if partes:
            self.lbl_resumen.setText(
                self.lbl_resumen.text() + "\nRecién: " + " · ".join(partes))
        if problemas:
            resto = len(problemas) - 8
            QMessageBox.warning(
                self, "Archivos con problemas",
                f"Series nuevas: {len(nuevas)}. "
                f"Actualizadas: {len(cambiadas)}.\n\nRevisa:\n"
                + "\n".join(problemas[:8])
                + (f"\n… y {resto} más" if resto > 0 else ""))
        self._parametros_cambiaron()

    @property
    def _nombre_archivo(self) -> str:
        """Los archivos cargados, como van en la portada del informe."""
        n = len(self._archivos)
        return ", ".join(self._archivos[:3]) + (f" (+{n - 3})" if n > 3 else "")

    def _leer_archivo(self, ruta: str) -> dict[str, pd.Series]:
        """Las series de un archivo, que puede traer varias."""
        series = {n: s for n, s in self._leer_series(ruta).items() if len(s)}
        if not series:
            raise ValueError("no tiene mediciones")
        return series

    @staticmethod
    def _leer_series(ruta: str) -> dict[str, pd.Series]:
        ext = os.path.splitext(ruta)[1].lower()
        base = os.path.splitext(os.path.basename(ruta))[0]

        # Tucson multi-serie (.rwl y .txt)
        if ext in (".rwl", ".txt"):
            try:
                multi = leer_tucson_multi(ruta)
                if multi:
                    return {nombre: pd.to_numeric(
                                df["Ancho_mm"], errors="coerce").dropna()
                            for nombre, df in multi.items()}
            except Exception:
                pass

        # Planillas y tabulares con varias columnas
        if _es_planilla(ext) or ext in (".csv", ".tsv"):
            try:
                hojas = leer_columna_multi_hojas(ruta)
                series = {}
                for hoja, df in hojas.items():
                    for col in df.columns:
                        s = pd.to_numeric(df[col], errors="coerce").dropna()
                        if len(s) < 10:
                            continue
                        nombre = str(col) if len(df.columns) > 1 else base
                        if hoja and len(hojas) > 1:
                            nombre = f"{hoja}_{nombre}"
                        series[nombre] = s
                if series:
                    return series
            except Exception:
                pass

        # Una sola serie
        df, nombre = leer_tabular(ruta)
        return {nombre or base: pd.to_numeric(
            df["Ancho_mm"], errors="coerce").dropna()}

    def _refrescar_lista(self):
        self.lista.clear()
        for nombre in sorted(self.series):
            s = self.series[nombre]
            it = QListWidgetItem(
                f"{nombre}   ({int(s.index.min())}–{int(s.index.max())}, "
                f"{len(s)} años)")
            it.setData(Qt.ItemDataRole.UserRole, nombre)
            self.lista.addItem(it)
        if self.series:
            p = min(int(s.index.min()) for s in self.series.values())
            u = max(int(s.index.max()) for s in self.series.values())
            total = sum(len(s) for s in self.series.values())
            self.lbl_resumen.setText(
                f"{len(self.series)} series · {p}–{u} · {total} anillos")
        else:
            self.lbl_resumen.setText("Sin series cargadas.")
            self._archivos = []

    def quitar_seleccionadas(self):
        for it in self.lista.selectedItems():
            self.series.pop(it.data(Qt.ItemDataRole.UserRole), None)
        self._refrescar_lista()
        self._parametros_cambiaron()

    # ------------------------------------------------------------------
    # Análisis
    # ------------------------------------------------------------------
    def _opciones_actuales(self) -> dict:
        return {
            "largo_segmento": self.spin_segmento.value(),
            "avance": self.spin_avance.value(),
            "rigidez_spline": self.spin_spline.value(),
            "aplicar_log": self.chk_log.isChecked(),
            "aplicar_ar": self.chk_ar.isChecked(),
            "alfa": self.combo_conf.currentData(),
            "maestro_robusto": self.chk_robusto.isChecked(),
        }

    def _firma(self) -> tuple:
        """Identifica la corrida: series cargadas + opciones de cálculo.

        De cada serie van también los valores: con solo los nombres, volver a
        cargar una serie corregida dejaba el informe con las cifras viejas.
        Deliberadamente NO incluye las partes a imprimir.
        """
        return (tuple((n, hash(s.index.to_numpy().tobytes()
                               + s.to_numpy().tobytes()))
                      for n, s in sorted(self.series.items())),
                tuple(sorted(self._opciones_actuales().items())))

    def analizar(self):
        if len(self.series) < 3:
            QMessageBox.warning(
                self, "Faltan series",
                "Carga al menos 3 series: el maestro se construye excluyendo "
                "la serie que se evalúa, así que con menos no queda nada con "
                "qué compararla.")
            return
        if self._hilo is not None and self._hilo.isRunning():
            return

        # Si nada cambió salvo qué partes mostrar, basta con reformatear.
        if self._resultado is not None and self._firma() == self._firma_resultado:
            self._reformatear()
            return

        self.btn_correr.setEnabled(False)
        self.btn_cancelar.setVisible(True)
        self.barra.setVisible(True)
        self.barra.setValue(0)
        self.texto.setPlainText("Analizando…")

        self._firma_corrida = self._firma()
        self._hilo = _HiloAnalisis(dict(self.series), self._opciones_actuales(),
                                   self)
        self._hilo.avance.connect(self._on_avance)
        self._hilo.terminado.connect(self._on_terminado)
        self._hilo.fallado.connect(self._on_fallado)
        self._hilo.start()

    def _parametros_cambiaron(self, *_):
        """Reacciona a un cambio de opción o de las series: vuelve a
        analizar si ya había un resultado; si no, solo deja el botón listo."""
        if self._resultado is None or len(self.series) < 3:
            return
        if self._hilo is not None and self._hilo.isRunning():
            return   # al terminar se vuelve a mirar
        if self._firma() == self._firma_resultado:
            return
        self._firma_resultado = None
        self.analizar()

    def nuevo_analisis(self):
        """Deja la pestaña en blanco para empezar con otro conjunto."""
        if self._hilo is not None and self._hilo.isRunning():
            self._hilo.cancelar()
            self._hilo.wait(3000)
        if self.series:
            r = QMessageBox.question(
                self, "Nuevo análisis",
                f"Se van a descartar {len(self.series)} serie(s) cargada(s) "
                "y el informe actual.\n\n¿Continuar?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if r != QMessageBox.StandardButton.Yes:
                return
        self.series = {}
        self._resultado = None
        self._informe = ""
        self._firma_resultado = None
        self._archivos = []
        self.texto.setPlainText("")
        self.btn_exportar.setEnabled(False)
        self.btn_copiar.setEnabled(False)
        self.barra.setVisible(False)
        self.btn_cancelar.setVisible(False)
        self.btn_correr.setEnabled(True)
        self._refrescar_lista()

    def _cancelar(self):
        if self._hilo is not None and self._hilo.isRunning():
            self._hilo.cancelar()

    def _on_avance(self, fraccion: float, texto: str):
        self.barra.setValue(int(max(0.0, min(1.0, fraccion)) * 100))
        self.barra.setFormat(f"{texto}  %p%")

    def _on_terminado(self, resultado):
        self._resultado = resultado
        # La de cuando empezó: si mientras tanto se agregaron series o cambió
        # una opción, este resultado no las tiene.
        self._firma_resultado = self._firma_corrida
        self._fin_de_corrida()
        self._reformatear()
        self._parametros_cambiaron()

    def _on_fallado(self, mensaje: str):
        self._fin_de_corrida()
        self.texto.setPlainText(f"No se pudo completar el análisis:\n\n{mensaje}")

    def _fin_de_corrida(self):
        self.btn_correr.setEnabled(True)
        self.btn_cancelar.setVisible(False)
        self.barra.setVisible(False)
        self._hilo = None

    def _reformatear(self):
        """Regenera el texto del informe SIN volver a calcular nada."""
        if self._resultado is None:
            return
        self._informe = _sal.generar_informe(
            self._resultado,
            titulo=(self._nombre_archivo
                    or f"Colección de {self._resultado['n_series']} series"),
            partes=self.input_partes.currentData())
        self.texto.setPlainText(self._informe)
        self.texto.moveCursor(self.texto.textCursor().MoveOperation.Start)
        self.btn_exportar.setEnabled(True)
        self.btn_copiar.setEnabled(True)

    # ------------------------------------------------------------------
    # Salida
    # ------------------------------------------------------------------
    def exportar(self):
        if not self._informe:
            return
        carpeta = self._ultima_carpeta("cofecha/carpeta_salida") \
            or self._ultima_carpeta()
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Guardar informe",
            os.path.join(carpeta, "cofecha.OUT") if carpeta else "cofecha.OUT",
            "Informe COFECHA (*.OUT);;Texto (*.txt)",
            options=QFileDialog.Option.DontUseNativeDialog)
        if not ruta:
            return
        self._recordar_carpeta(ruta, "cofecha/carpeta_salida")
        try:
            with open(ruta, "w", encoding="utf-8") as f:
                f.write(self._informe)
            QMessageBox.information(self, "Guardado",
                                    f"Informe guardado en:\n{ruta}")
        except Exception as e:
            QMessageBox.warning(self, "Error al guardar", str(e))

    def copiar(self):
        if self._informe:
            QApplication.clipboard().setText(self._informe)
