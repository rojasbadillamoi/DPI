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
import re
from html import escape

import pandas as pd

from PyQt6.QtCore import Qt, QThread, QTimer, pyqtSignal, QSettings, QEvent
from PyQt6.QtGui import (
    QColor, QFont, QKeySequence, QPainter, QPen, QShortcut, QStandardItem,
    QStandardItemModel, QTextCursor, QTextFormat,
)
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QListWidget,
    QListWidgetItem, QSpinBox, QCheckBox, QComboBox, QPlainTextEdit,
    QFileDialog, QMessageBox, QGroupBox, QFormLayout, QSplitter,
    QApplication, QAbstractItemView, QProgressBar, QCompleter, QLineEdit,
    QSizePolicy, QTextEdit,
)

import modulo_cofecha as _cof
import modulo_cofecha_salida as _sal
import modulo_envio as _env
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

# Color con que se marca cada serie elegida en el informe, y cuánto se nota
# (de 255). Con más series a la vez los colores ya no se distinguen.
COLORES_MARCA = ("#5bc0de", "#f0ad4e", "#9b59b6", "#5cb85c",
                 "#e667a9", "#1abc9c", "#d9534f", "#8d9db6")
OPACIDAD_MARCA = 62


def orden_alfanumerico(nombre: str) -> tuple:
    """Clave para ordenar códigos con sus números como números: COS4 va antes
    que COS10. Sin mirar mayúsculas."""
    trozos = re.split(r"([0-9]+)", nombre.casefold())
    # Los trozos impares son siempre los números; así nunca se compara un
    # número con un texto.
    return ([int(t) if k % 2 else t for k, t in enumerate(trozos)], nombre)


def buscar_series(texto: str, nombres, numeros: dict[str, int]) -> list[str]:
    """Las series que calzan con `texto`, la más probable primero.

    `texto` puede ser el código, entero o una parte, o un número: el que va
    dentro del código, con o sin ceros (4 encuentra COS04A), o el Nº que la
    serie lleva en el informe (`numeros`). El del código va primero.
    """
    t = texto.strip().casefold()
    if not t:
        return []
    n = int(t) if t.isdecimal() else None
    halladas = []
    for k, nombre in enumerate(nombres):
        cod = nombre.casefold()
        if cod == t:
            puesto = 0
        elif n is not None and n in map(int, re.findall(r"[0-9]+", cod)):
            puesto = 1
        elif n is not None and t[0] != "0" and numeros.get(nombre) == n:
            puesto = 2
        elif cod.startswith(t):
            puesto = 3
        elif t in cod:
            puesto = 4
        else:
            continue
        halladas.append((puesto, numeros.get(nombre, 0), k, nombre))
    return [h[-1] for h in sorted(halladas)]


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
        # En este orden van en la lista y en el informe: cada carga en orden
        # alfanumérico, la más reciente arriba (ver agregar_archivos).
        self.series: dict[str, pd.Series] = {}
        self._resultado = None
        self._informe = ""
        self._mapa = None     # dónde sale cada serie, si hay informe a la vista
        self._ancla = None    # la última aparición a la que se fue
        self._busqueda = ("", 0)   # lo último buscado con Enter, y cuál se dio
        self._hilo = None
        # Firma de las opciones con las que se calculó `_resultado`. Sirve
        # para no recalcular cuando lo único que cambia es qué partes
        # imprimir: eso es formato, no análisis.
        self._firma_resultado = None
        self._firma_corrida = None   # la del análisis que está corriendo
        # Archivos cargados: COFECHA los imprime en la portada como "File of
        # DATED series", y era lo que DPI no mostraba.
        self._archivos: list[str] = []
        # Las que llegaron de la pestaña de medición sin guardarse, como eran al
        # llegar: {nombre: Envio}.
        self._de_medicion: dict[str, _env.Envio] = {}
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
        self.lista.setToolTip(
            "Elige una serie y se marca con color en todas las partes del\n"
            "informe. Con Ctrl puedes elegir varias, cada una con su color.")
        self.lista.itemSelectionChanged.connect(self._marcar_series)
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
        lay_der.addLayout(self._construir_buscador())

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
        self.buscador.installEventFilter(self)   # Esc
        # Los archivos que se arrastran son para la pestaña: sin esto, los
        # campos de texto se quedaban con la ruta escrita.
        for w in (self.texto, self.texto.viewport(), self.buscador,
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
    # Buscar una serie y seguirla por el informe
    # ------------------------------------------------------------------
    def _construir_buscador(self) -> QHBoxLayout:
        fila = QHBoxLayout()
        self.buscador = QLineEdit()
        self.buscador.setPlaceholderText("🔎 Buscar serie: número o código")
        self.buscador.setToolTip(
            "Escribe el código, entero o una parte, o un número: el que lleva\n"
            "en su código o el Nº de la serie en el informe.\n\n"
            "Enter va a la primera de la lista; otra vez Enter, a la que sigue.\n"
            "Ctrl+F para llegar aquí, Esc para borrar.")
        self.buscador.setClearButtonEnabled(True)
        self.buscador.setMinimumWidth(170)
        self.buscador.setMaximumWidth(320)
        # La lista que se abre la ordena `buscar_series`; QCompleter solo la
        # muestra, y al elegir escribe el código (el dato), no el rótulo.
        self._opciones_busqueda = QStandardItemModel(self)
        comp = QCompleter(self._opciones_busqueda, self)
        comp.setCompletionMode(
            QCompleter.CompletionMode.UnfilteredPopupCompletion)
        comp.setCompletionRole(Qt.ItemDataRole.UserRole)
        comp.setMaxVisibleItems(12)
        comp.activated[str].connect(self._elegir_serie)
        self.buscador.setCompleter(comp)
        self.buscador.textEdited.connect(self._al_escribir_busqueda)
        self.buscador.returnPressed.connect(self._buscar)
        fila.addWidget(self.buscador, 2)

        self.btn_anterior = QPushButton("◀")
        self.btn_anterior.setToolTip(
            "Ir al lugar anterior del informe donde sale (Mayús+F3)")
        self.btn_anterior.clicked.connect(lambda: self._ir_al_lado(-1))
        self.btn_siguiente = QPushButton("▶")
        self.btn_siguiente.setToolTip(
            "Ir al lugar siguiente del informe donde sale (F3)")
        self.btn_siguiente.clicked.connect(lambda: self._ir_al_lado(+1))
        for b in (self.btn_anterior, self.btn_siguiente):
            b.setStyleSheet("min-width:28px; padding:6px 2px;")
            b.setFixedWidth(34)
            b.setEnabled(False)
            fila.addWidget(b)

        self.lbl_serie = QLabel()
        # Que un texto largo no ensanche la ventana
        self.lbl_serie.setSizePolicy(QSizePolicy.Policy.Ignored,
                                     QSizePolicy.Policy.Preferred)
        fila.addWidget(self.lbl_serie, 3)

        for tecla, accion in (("Ctrl+F", self._enfocar_buscador),
                              ("F3", lambda: self._ir_al_lado(+1)),
                              ("Shift+F3", lambda: self._ir_al_lado(-1))):
            QShortcut(QKeySequence(tecla), self).activated.connect(accion)
        return fila

    def _enfocar_buscador(self):
        self.buscador.setFocus()
        self.buscador.selectAll()

    def _candidatas(self, texto: str) -> list[str]:
        return buscar_series(texto, self.series,
                             self._mapa.numeros if self._mapa else {})

    def _al_escribir_busqueda(self, texto: str):
        halladas = self._candidatas(texto)
        self._opciones_busqueda.clear()
        if len(halladas) == 1:
            self._elegir_serie(halladas[0])
            return
        numeros = self._mapa.numeros if self._mapa else {}
        for nombre in halladas[:50]:
            n = numeros.get(nombre)
            it = QStandardItem(f"{nombre}   ·   Nº {n}" if n else nombre)
            it.setData(nombre, Qt.ItemDataRole.UserRole)
            self._opciones_busqueda.appendRow(it)
        if texto.strip() and not halladas:
            self._decir_que_no_hay(texto)
        else:
            self._describir_marcadas()

    def _buscar(self):
        """Enter en el buscador: la primera que calza y, al repetirlo, la
        siguiente. Si es una sola, su próximo lugar en el informe."""
        texto = self.buscador.text().strip()
        halladas = self._candidatas(texto)
        if not halladas:
            if texto:
                self._decir_que_no_hay(texto)
            return
        if halladas[0].casefold() == texto.casefold():
            halladas = halladas[:1]     # código completo: no hay duda
        repetida = self._busqueda[0] == texto
        cual = (self._busqueda[1] + 1) % len(halladas) if repetida else 0
        self._busqueda = (texto, cual)
        if (repetida and len(halladas) == 1
                and self._elegidas() == halladas):
            self._ir_al_lado(+1)
        else:
            self._elegir_serie(halladas[cual])

    def _decir_que_no_hay(self, texto: str):
        self.lbl_serie.setText(
            f"<span style='color:{color_secundario()};'>Ninguna serie con "
            f"«{escape(texto.strip())}»</span>")
        self.lbl_serie.setToolTip("")

    def _elegir_serie(self, nombre: str):
        """La elige en la lista de la izquierda y va a ella en el informe."""
        for k in range(self.lista.count()):
            it = self.lista.item(k)
            if it.data(Qt.ItemDataRole.UserRole) == nombre:
                self.lista.blockSignals(True)
                self.lista.clearSelection()
                self.lista.setCurrentItem(it)
                it.setSelected(True)
                self.lista.blockSignals(False)
                self.lista.scrollToItem(it)
                self._marcar_series()
                return

    def _elegidas(self) -> list[str]:
        items = sorted(self.lista.selectedItems(), key=self.lista.row)
        return [it.data(Qt.ItemDataRole.UserRole) for it in items]

    def _apariciones(self) -> list:
        """Dónde salen en el informe las series elegidas, de arriba a abajo."""
        elegidas = self._elegidas()
        if self._mapa is None or len(elegidas) > len(COLORES_MARCA):
            return []
        return sorted((a for n in elegidas for a in self._mapa.series.get(n, ())),
                      key=lambda a: a.desde)

    def _marcar_series(self, mover: bool = True):
        """Pinta en el informe las líneas de las series elegidas en la lista."""
        marcas = []
        lugares = self._apariciones()
        if lugares:
            doc = self.texto.document()
            for nombre, tono in zip(self._elegidas(), COLORES_MARCA):
                color = QColor(tono)
                color.setAlpha(OPACIDAD_MARCA)
                for a in self._mapa.series.get(nombre, ()):
                    for n in range(a.desde, a.hasta + 1):
                        m = QTextEdit.ExtraSelection()
                        m.cursor = QTextCursor(doc.findBlockByNumber(n))
                        m.format.setBackground(color)
                        m.format.setProperty(
                            QTextFormat.Property.FullWidthSelection, True)
                        marcas.append(m)
        self.texto.setExtraSelections(marcas)
        if self._ancla not in lugares:
            self._ancla = None
        if mover and lugares:
            self._acercar(lugares)
        for b in (self.btn_anterior, self.btn_siguiente):
            b.setEnabled(bool(lugares))
        self._describir_marcadas()

    def _a_la_vista(self) -> tuple[int, int]:
        """(primera línea del informe que se ve, cuántas se ven)."""
        alto = (self.texto.viewport().height()
                // max(1, self.texto.fontMetrics().lineSpacing()))
        return self.texto.verticalScrollBar().value(), max(1, alto)

    def _acercar(self, lugares: list):
        """Muestra la serie recién elegida sin sacar a quien lee de la parte
        en que está: si ahí no sale, va al lugar siguiente."""
        arriba, alto = self._a_la_vista()
        a_la_vista = [a for a in lugares
                      if arriba <= a.desde < arriba + 0.8 * alto]
        if a_la_vista:
            self._ancla = a_la_vista[0]
            return
        aqui = arriba + alto // 4
        parte = max((p for p in self._mapa.partes if p[1] <= aqui),
                    key=lambda p: p[1], default=(0, 0))[0]
        misma = [a for a in lugares if a.parte == parte]
        if misma:
            self._ir_a(min(misma, key=lambda a: abs(a.desde - aqui)))
        else:
            self._ir_a(next((a for a in lugares if a.desde >= aqui),
                            lugares[0]))

    def _ir_a(self, lugar):
        _, alto = self._a_la_vista()
        self._ancla = lugar
        # Solo en vertical: si el informe está corrido hacia el lado, se queda
        self.texto.verticalScrollBar().setValue(lugar.desde - alto // 4)

    def _ir_al_lado(self, paso: int):
        """Va al lugar siguiente (+1) o anterior (−1) de las elegidas."""
        lugares = self._apariciones()
        if not lugares:
            return
        arriba, alto = self._a_la_vista()
        if (self._ancla in lugares
                and arriba <= self._ancla.desde < arriba + alto):
            k = lugares.index(self._ancla) + paso
        else:   # se movió a mano: desde lo que está mirando
            aqui = arriba + alto // 4
            antes = sum(a.desde < aqui for a in lugares)
            k = antes if paso > 0 else antes - 1
        self._ir_a(lugares[k % len(lugares)])
        self._describir_marcadas()

    def _describir_marcadas(self):
        """Escribe al lado del buscador qué serie se sigue y dónde está."""
        elegidas = self._elegidas()
        if not elegidas:
            texto = ""
        elif len(elegidas) > len(COLORES_MARCA):
            texto = (f"Elige hasta {len(COLORES_MARCA)} series para verlas "
                     "marcadas en el informe")
        else:
            nombres = []
            for nombre, tono in zip(elegidas, COLORES_MARCA):
                c = QColor(tono)
                nombres.append(
                    f"<b style='background-color:rgba({c.red()},{c.green()},"
                    f"{c.blue()},{OPACIDAD_MARCA / 255:.2f});'>"
                    f"&nbsp;{escape(nombre)}&nbsp;</b>")
            texto = " ".join(nombres)
            if self._mapa is not None:
                lugares = self._apariciones()
                if len(elegidas) == 1 and elegidas[0] in self._mapa.numeros:
                    texto += f" Nº {self._mapa.numeros[elegidas[0]]}"
                if not lugares:
                    texto += " · no sale en este informe"
                elif self._ancla in lugares:
                    texto += (f" · Parte {self._ancla.parte} "
                              f"({lugares.index(self._ancla) + 1} de "
                              f"{len(lugares)})")
        self.lbl_serie.setText(texto)
        self.lbl_serie.setToolTip(", ".join(elegidas[:20]))

    def _mostrar_texto(self, texto: str, mapa=None):
        """Cambia lo que muestra el panel del informe. `mapa` va solo cuando
        es un informe; con un aviso no hay series que marcar."""
        self._mapa, self._ancla = mapa, None
        self.texto.setExtraSelections([])
        self.texto.setPlainText(texto)
        self._marcar_series(mover=False)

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
        if (obj is self.buscador and event.type() == QEvent.Type.KeyPress
                and event.key() == Qt.Key.Key_Escape):
            self.buscador.clear()
            return True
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
        arrastradas. Las nuevas van arriba, en orden alfanumérico entre ellas.
        Las que ya estaban se actualizan con lo que diga el archivo, sin
        cambiar de lugar. Si ya había un informe, se vuelve a analizar."""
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
                    self._de_medicion.pop(nombre, None)   # ya es de un archivo
        finally:
            QApplication.restoreOverrideCursor()

        self._series_sumadas(nuevas, cambiadas, iguales)
        if problemas:
            resto = len(problemas) - 8
            QMessageBox.warning(
                self, "Archivos con problemas",
                f"Series nuevas: {len(nuevas)}. "
                f"Actualizadas: {len(cambiadas)}.\n\nRevisa:\n"
                + "\n".join(problemas[:8])
                + (f"\n… y {resto} más" if resto > 0 else ""))
        self._parametros_cambiaron()

    def recibir_de_medicion(self, envios: list[_env.Envio]) -> bool:
        """Radios de la pestaña de medición, sin guardar en un archivo. Los que
        ya se habían enviado se actualizan en su lugar. False si se canceló."""
        pasos = _env.resolver(self, envios, self.series, self._de_medicion,
                              "COFECHA")
        if pasos is None:
            return False
        nuevas, cambiadas, iguales = [], [], []
        for p in pasos:
            if p.previa is not None:
                # El radio se terminó con otro nombre: es la misma serie
                self._de_medicion.pop(p.previa, None)
                if p.nombre in self.series:
                    del self.series[p.previa]
                else:
                    self.series = {(p.nombre if n == p.previa else n): s
                                   for n, s in self.series.items()}
            if not p.cambia:
                iguales.append(p.nombre)
                self._de_medicion.setdefault(p.nombre, p.envio)
                continue
            (cambiadas if p.nombre in self.series else nuevas).append(p.nombre)
            self.series[p.nombre] = p.envio.serie.copy()
            self._de_medicion[p.nombre] = p.envio
            if p.envio.archivo not in self._archivos:
                self._archivos.append(p.envio.archivo)
        self._series_sumadas(nuevas, cambiadas, iguales)
        if len(self.series) < 3:
            self.lbl_resumen.setText(
                self.lbl_resumen.text()
                + "\nFaltan series: el análisis necesita al menos 3.")
        self._elegir_serie(pasos[0].nombre)
        self._parametros_cambiaron()
        return True

    def _series_sumadas(self, nuevas: list[str], cambiadas: list[str],
                        iguales: list[str]):
        """Pone arriba las nuevas y dice qué cambió en la lista."""
        if nuevas:
            arriba = sorted(nuevas, key=orden_alfanumerico)
            ya_estaban = [n for n in self.series if n not in set(nuevas)]
            self.series = {n: self.series[n] for n in arriba + ya_estaban}
        self._refrescar_lista()
        if nuevas:
            self.lista.scrollToTop()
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
        elegidas = set(self._elegidas())
        self.lista.blockSignals(True)
        self.lista.clear()
        for nombre, s in self.series.items():
            it = QListWidgetItem(
                f"{nombre}   ({int(s.index.min())}–{int(s.index.max())}, "
                f"{len(s)} años)")
            it.setData(Qt.ItemDataRole.UserRole, nombre)
            envio = self._de_medicion.get(nombre)
            if envio is not None:
                letra = it.font()
                letra.setItalic(True)
                it.setFont(letra)
                it.setToolTip(f"📤 Viene de la medición de {envio.archivo}, "
                              "sin pasar por un archivo.")
            self.lista.addItem(it)
            it.setSelected(nombre in elegidas)
        self.lista.blockSignals(False)
        self._marcar_series(mover=False)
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
            nombre = it.data(Qt.ItemDataRole.UserRole)
            self.series.pop(nombre, None)
            self._de_medicion.pop(nombre, None)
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
        cargar una serie corregida dejaba el informe con las cifras viejas. El
        orden también cuenta: es el Nº de cada una en el informe.
        Deliberadamente NO incluye las partes a imprimir.
        """
        return (tuple((n, hash(s.index.to_numpy().tobytes()
                               + s.to_numpy().tobytes()))
                      for n, s in self.series.items()),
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
        self._mostrar_texto("Analizando…")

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
        self._de_medicion = {}
        self._resultado = None
        self._informe = ""
        self._firma_resultado = None
        self._archivos = []
        self._mostrar_texto("")
        self.buscador.clear()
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
        self._mostrar_texto(f"No se pudo completar el análisis:\n\n{mensaje}")

    def _fin_de_corrida(self):
        self.btn_correr.setEnabled(True)
        self.btn_cancelar.setVisible(False)
        self.barra.setVisible(False)
        self._hilo = None

    def _reformatear(self):
        """Regenera el texto del informe SIN volver a calcular nada."""
        if self._resultado is None:
            return
        mapa = _sal.armar_informe(
            self._resultado,
            titulo=(self._nombre_archivo
                    or f"Colección de {self._resultado['n_series']} series"),
            partes=self.input_partes.currentData())
        self._informe = mapa.texto
        self._mostrar_texto(self._informe, mapa)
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
