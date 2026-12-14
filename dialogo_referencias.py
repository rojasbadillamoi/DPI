"""
dialogo_referencias.py — Ventana de la búsqueda regional de referencias.

Compara una serie del panel de Co-datación con todas las cronologías de una
carpeta (ver `modulo_referencias`), muestra el ranking y la posición que
respaldan las referencias juntas, y deja cargar la referencia elegida o
aplicar la posición a la serie (queda en el historial).
"""

from __future__ import annotations

import os

import numpy as np
from PyQt6.QtCore import Qt, QSettings
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog,
    QDoubleSpinBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QMessageBox, QProgressDialog, QPushButton,
    QRadioButton, QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

import modulo_referencias as _mr
from estilos import color_secundario

_CLAVE = "referencias/"

# Separación (en desviaciones de la t combinada) entre la mejor posición y la
# siguiente. Medido dejando fuera el sitio de la serie (7 sitios, 39 series,
# segmentos flotantes de 100 y 200 años, 32 colecciones de referencia): con
# 3 o más acertó 39 de 39; entre 2 y 3, 8 de 9; bajo 2, 9 de 30.
Z_RESPALDADA = 3.0
Z_PROBABLE = 2.0

_ESTILO_CHK = (
    "QCheckBox::indicator, QRadioButton::indicator{width:14px; height:14px;"
    " border:2px solid #888; background:transparent;}"
    "QCheckBox::indicator{border-radius:2px;}"
    "QRadioButton::indicator{border-radius:8px;}"
    "QCheckBox::indicator:checked, QRadioButton::indicator:checked"
    "{border:2px solid #FF8C00; background:#FF8C00;}")

# Una sola biblioteca por sesión: las referencias leídas quedan en memoria.
_BIBLIOTECA = None


def _biblioteca():
    global _BIBLIOTECA
    if _BIBLIOTECA is None:
        _BIBLIOTECA = _mr.Biblioteca()
    return _BIBLIOTECA


def _fmt(x, nd=2):
    if x is None:
        return "—"
    try:
        if not np.isfinite(x):
            return "—"
    except TypeError:
        return str(x)
    return f"{x:.{nd}f}".replace(".", ",")


def _item(texto, valor=None, alinear=True):
    it = QTableWidgetItem(texto)
    if valor is not None:
        it.setData(Qt.ItemDataRole.UserRole, valor)
    if alinear:
        it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
    return it


class DialogoBusquedaReferencias(QDialog):
    """Ranking de cronologías candidatas para una serie."""

    def __init__(self, panel, serie_inicial: str | None = None, parent=None):
        super().__init__(parent or panel)
        self.setWindowTitle("Buscar referencias en una carpeta")
        self.resize(1080, 720)
        self._panel = panel
        self._res = None
        self._refs_cargadas: list[dict] = []
        cfg = QSettings("MoiCedrus", "DPI")

        lay = QVBoxLayout(self)
        info = QLabel(
            f"<span style='color:{color_secundario()}; font-size:11px;'>"
            "Compara la serie con todas las cronologías de una carpeta (.crn, "
            "colecciones .rwl/.txt y cronologías exportadas por DPI), todas "
            "estandarizadas como COFECHA. Si la serie o su árbol están en una "
            "colección, esa maestra se arma sin ellos. Para una serie "
            "flotante, la posición la deciden <b>todas las referencias "
            "juntas</b>; una sola puede coincidir por azar. Un candidato no "
            "es una datación: confírmalo en el skeleton y en el cofechado."
            "</span>")
        info.setWordWrap(True)
        lay.addWidget(info)

        form = QFormLayout()
        self.combo_serie = QComboBox()
        nombres = [n for n in panel.series_datos if not str(n).startswith("📚")]
        self.combo_serie.addItems(nombres)
        if serie_inicial in nombres:
            self.combo_serie.setCurrentText(serie_inicial)
        self.combo_serie.currentIndexChanged.connect(self._limpiar)
        form.addRow("Serie:", self.combo_serie)

        fila = QHBoxLayout()
        self.txt_carpeta = QLineEdit(cfg.value(_CLAVE + "carpeta", "", type=str))
        self.txt_carpeta.setPlaceholderText("Carpeta con las cronologías de referencia")
        fila.addWidget(self.txt_carpeta, 1)
        b = QPushButton("Elegir…")
        b.clicked.connect(self._elegir_carpeta)
        fila.addWidget(b)
        self.chk_sub = QCheckBox("Subcarpetas")
        self.chk_sub.setChecked(cfg.value(_CLAVE + "subcarpetas", True, type=bool))
        self.chk_sub.setStyleSheet(_ESTILO_CHK)
        fila.addWidget(self.chk_sub)
        form.addRow("Referencias:", fila)
        lay.addLayout(form)

        cajas = QHBoxLayout()
        g_pos = QGroupBox("Posición de la serie")
        lp = QFormLayout(g_pos)
        self.rb_fechada = QRadioButton("Fechada: probar alrededor de su datación")
        self.rb_flotante = QRadioButton("Flotante: probar todas las posiciones")
        for rb in (self.rb_fechada, self.rb_flotante):
            rb.setStyleSheet(_ESTILO_CHK)
        flot = cfg.value(_CLAVE + "flotante", False, type=bool)
        (self.rb_flotante if flot else self.rb_fechada).setChecked(True)
        lp.addRow(self.rb_fechada)
        lp.addRow(self.rb_flotante)
        self.spin_desf = QSpinBox()
        self.spin_desf.setRange(1, 100)
        self.spin_desf.setValue(cfg.value(_CLAVE + "max_desfase",
                                          _mr.MAX_DESFASE_DEFECTO, type=int))
        self.spin_desf.setSuffix(" años")
        lp.addRow("Desfase máximo (fechada): ±", self.spin_desf)
        self.spin_solape = QSpinBox()
        self.spin_solape.setRange(20, 500)
        self.spin_solape.setValue(cfg.value(_CLAVE + "solape",
                                            _mr.SOLAPE_MIN_DEFECTO, type=int))
        self.spin_solape.setSuffix(" años")
        lp.addRow("Solape mínimo:", self.spin_solape)
        self.spin_t = QDoubleSpinBox()
        self.spin_t.setRange(1.0, 20.0)
        self.spin_t.setSingleStep(0.5)
        self.spin_t.setValue(cfg.value(_CLAVE + "umbral_t", _mr.T_UMBRAL_DEFECTO,
                                       type=float))
        lp.addRow("t destacada desde:", self.spin_t)
        cajas.addWidget(g_pos, 1)

        g_sitio = QGroupBox("Sitio de la muestra (opcional)")
        ls = QFormLayout(g_sitio)
        self.chk_sitio = QCheckBox("Usar coordenadas: distancia y radio")
        self.chk_sitio.setStyleSheet(_ESTILO_CHK)
        self.chk_sitio.setChecked(cfg.value(_CLAVE + "usar_sitio", False, type=bool))
        ls.addRow(self.chk_sitio)
        self.spin_lat = QDoubleSpinBox()
        self.spin_lat.setRange(-90, 90)
        self.spin_lat.setDecimals(4)
        self.spin_lat.setValue(cfg.value(_CLAVE + "lat", 0.0, type=float))
        self.spin_lon = QDoubleSpinBox()
        self.spin_lon.setRange(-180, 180)
        self.spin_lon.setDecimals(4)
        self.spin_lon.setValue(cfg.value(_CLAVE + "lon", 0.0, type=float))
        fl = QHBoxLayout()
        fl.addWidget(QLabel("lat"))
        fl.addWidget(self.spin_lat)
        fl.addWidget(QLabel("lon"))
        fl.addWidget(self.spin_lon)
        ls.addRow("Coordenadas (°):", fl)
        self.spin_radio = QSpinBox()
        self.spin_radio.setRange(0, 20000)
        self.spin_radio.setSingleStep(50)
        self.spin_radio.setSuffix(" km")
        self.spin_radio.setSpecialValueText("sin límite")
        self.spin_radio.setValue(cfg.value(_CLAVE + "radio", 0, type=int))
        ls.addRow("Radio:", self.spin_radio)
        ft = QHBoxLayout()
        self.txt_tabla = QLineEdit(cfg.value(_CLAVE + "tabla_sitios", "", type=str))
        self.txt_tabla.setPlaceholderText("CSV con código, latitud y longitud (p. ej. ficha de DendroRed)")
        ft.addWidget(self.txt_tabla, 1)
        bt = QPushButton("…")
        bt.setFixedWidth(30)
        bt.clicked.connect(self._elegir_tabla)
        ft.addWidget(bt)
        ls.addRow("Tabla de sitios:", ft)
        self.chk_sin_coord = QCheckBox("Incluir referencias sin coordenadas")
        self.chk_sin_coord.setStyleSheet(_ESTILO_CHK)
        self.chk_sin_coord.setChecked(cfg.value(_CLAVE + "sin_coord", True, type=bool))
        ls.addRow(self.chk_sin_coord)
        cajas.addWidget(g_sitio, 1)
        lay.addLayout(cajas)

        fila_b = QHBoxLayout()
        self.btn_buscar = QPushButton("🔎 Buscar")
        self.btn_buscar.setStyleSheet(
            "QPushButton{background-color:#2e86c1; color:white; font-weight:bold;"
            " padding:6px 14px; border-radius:4px;}"
            "QPushButton:hover{background-color:#3498db;}")
        self.btn_buscar.clicked.connect(self._buscar)
        fila_b.addWidget(self.btn_buscar)
        fila_b.addStretch()
        lay.addLayout(fila_b)

        self.lbl_resumen = QLabel("")
        self.lbl_resumen.setWordWrap(True)
        self.lbl_resumen.setTextFormat(Qt.TextFormat.RichText)
        lay.addWidget(self.lbl_resumen)

        self.tabla = QTableWidget(0, 0)
        self.tabla.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabla.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.itemSelectionChanged.connect(self._actualizar_botones)
        lay.addWidget(self.tabla, 1)

        botones = QHBoxLayout()
        self.btn_cargar = QPushButton("📚 Cargar como cronología")
        self.btn_cargar.setToolTip(
            "Agrega la referencia elegida a la lista de Co-datación como\n"
            "cronología (una colección se convierte en cronología residual,\n"
            "sin la serie ni su árbol si estaban en ella).")
        self.btn_cargar.clicked.connect(self._cargar_referencia)
        botones.addWidget(self.btn_cargar)
        self.btn_aplicar = QPushButton("📅 Aplicar esta posición")
        self.btn_aplicar.setToolTip(
            "Re-data la serie a la posición de la fila elegida.\n"
            "Queda en el historial con los estadísticos que la justifican.")
        self.btn_aplicar.clicked.connect(self._aplicar_posicion)
        botones.addWidget(self.btn_aplicar)
        self.btn_csv = QPushButton("💾 Exportar CSV…")
        self.btn_csv.clicked.connect(self._exportar)
        botones.addWidget(self.btn_csv)
        botones.addStretch()
        b_cerrar = QPushButton("Cerrar")
        b_cerrar.clicked.connect(self.accept)
        botones.addWidget(b_cerrar)
        lay.addLayout(botones)
        self._actualizar_botones()

    # ── Entradas ───────────────────────────────────────────────────────

    def _elegir_carpeta(self):
        c = QFileDialog.getExistingDirectory(
            self, "Carpeta de referencias", self.txt_carpeta.text() or os.path.expanduser("~"),
            QFileDialog.Option.DontUseNativeDialog)
        if c:
            self.txt_carpeta.setText(c)

    def _elegir_tabla(self):
        r, _ = QFileDialog.getOpenFileName(
            self, "Tabla de sitios", os.path.dirname(self.txt_tabla.text()) or
            self.txt_carpeta.text() or os.path.expanduser("~"),
            "CSV (*.csv *.txt *.tsv);;Todos (*)",
            options=QFileDialog.Option.DontUseNativeDialog)
        if r:
            self.txt_tabla.setText(r)

    def _guardar_ajustes(self):
        cfg = QSettings("MoiCedrus", "DPI")
        for k, v in (("carpeta", self.txt_carpeta.text()),
                     ("subcarpetas", self.chk_sub.isChecked()),
                     ("flotante", self.rb_flotante.isChecked()),
                     ("max_desfase", self.spin_desf.value()),
                     ("solape", self.spin_solape.value()),
                     ("umbral_t", self.spin_t.value()),
                     ("usar_sitio", self.chk_sitio.isChecked()),
                     ("lat", self.spin_lat.value()), ("lon", self.spin_lon.value()),
                     ("radio", self.spin_radio.value()),
                     ("tabla_sitios", self.txt_tabla.text()),
                     ("sin_coord", self.chk_sin_coord.isChecked())):
            cfg.setValue(_CLAVE + k, v)

    def _limpiar(self, *_):
        self._res = None
        self.tabla.setRowCount(0)
        self.lbl_resumen.setText("")
        self._actualizar_botones()

    # ── Búsqueda ───────────────────────────────────────────────────────

    def _buscar(self):
        nombre = self.combo_serie.currentText()
        carpeta = self.txt_carpeta.text().strip()
        if not nombre or nombre not in self._panel.series_datos:
            QMessageBox.warning(self, "Sin serie", "Elige una serie de la lista.")
            return
        if not carpeta or not os.path.isdir(carpeta):
            QMessageBox.warning(self, "Sin carpeta",
                                "Elige la carpeta con las cronologías de referencia.")
            return
        self._guardar_ajustes()
        bib = _biblioteca()
        rutas = bib.archivos(carpeta, self.chk_sub.isChecked())
        if not rutas:
            QMessageBox.information(self, "Sin archivos",
                                    "La carpeta no tiene archivos .crn, .rwl o .txt.")
            return
        prog = QProgressDialog("Leyendo referencias…", "Cancelar", 0, len(rutas), self)
        prog.setWindowTitle("Búsqueda de referencias")
        prog.setWindowModality(Qt.WindowModality.WindowModal)
        prog.setMinimumDuration(300)

        def _avance(i, n, ruta):
            prog.setValue(i)
            prog.setLabelText(f"Leyendo {os.path.basename(ruta)} ({i + 1} de {n})…"
                              "\nLa primera vez tarda; después queda en caché.")
            QApplication.processEvents()
            return not prog.wasCanceled()

        refs = bib.cargar(carpeta, self.chk_sub.isChecked(), progreso=_avance)
        cancelado = prog.wasCanceled()
        prog.close()
        if not refs:
            QMessageBox.information(self, "Sin referencias",
                                    "No se pudo leer ninguna cronología en la carpeta.")
            return

        n_coord = 0
        tabla = self.txt_tabla.text().strip()
        if tabla:
            try:
                n_coord = _mr.completar_coordenadas(refs, _mr.leer_tabla_sitios(tabla))
            except (OSError, ValueError) as exc:
                QMessageBox.warning(self, "Tabla de sitios",
                                    f"No se pudo usar la tabla de sitios:\n{exc}")
        sitio = None
        if self.chk_sitio.isChecked():
            sitio = (self.spin_lat.value(), self.spin_lon.value())

        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self._res = _mr.buscar(
                self._panel.series_datos[nombre]["Ancho_mm"], refs,
                nombre_serie=nombre, fechada=self.rb_fechada.isChecked(),
                max_desfase=self.spin_desf.value(),
                min_solape=self.spin_solape.value(),
                umbral_t=self.spin_t.value(), sitio=sitio,
                radio_km=self.spin_radio.value() or None,
                incluir_sin_coordenadas=self.chk_sin_coord.isChecked())
        except ValueError as exc:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "No se pudo buscar", str(exc))
            return
        finally:
            if QApplication.overrideCursor() is not None:
                QApplication.restoreOverrideCursor()
        self._res["parametros"]["carpeta"] = carpeta
        self._res["parametros"]["referencias_leidas"] = len(refs)
        self._res["parametros"]["no_legibles"] = len(bib.no_legibles)
        self._res["parametros"]["coordenadas_de_tabla"] = n_coord
        self._res["parametros"]["cancelado"] = cancelado
        self._mostrar()

    def _veredicto(self, c: dict) -> tuple[str, str]:
        z = c.get("z_separacion", float("nan"))
        if np.isfinite(z) and z >= Z_RESPALDADA:
            return "respaldada", "#5cb85c"
        if np.isfinite(z) and z >= Z_PROBABLE:
            return "probable", "#f0ad4e"
        return "sin posición clara", "#d9534f"

    def _mostrar(self):
        res = self._res
        p = res["parametros"]
        filas = res["filas"]
        fechada = p["fechada"]
        partes = []
        n_desc = sum(res["descartadas"].values())
        partes.append(
            f"<b>{len(filas)}</b> referencias comparadas de {p['referencias_leidas']} "
            f"leídas" + (f" ({n_desc} sin solape suficiente o fuera del radio)"
                         if n_desc else "")
            + (f"; {p['no_legibles']} archivos no eran cronologías"
               if p["no_legibles"] else "")
            + ("; <b>lectura cancelada</b>, faltan archivos" if p["cancelado"] else "")
            + ".")
        cons = res["consenso"]
        if fechada:
            altas = [f for f in filas if np.isfinite(f.get("t_en_0", np.nan))
                     and f["t_en_0"] >= p["umbral_t"]]
            otras = [f for f in filas if f["desfase"] != 0 and f["t"] >= p["umbral_t"]
                     and f["t"] > (f.get("t_en_0") or -np.inf) + 1.0]
            partes.append(
                f"En la datación actual ({p['anios_serie'][0]}–{p['anios_serie'][1]}), "
                f"<b>{len(altas)}</b> referencias con t ≥ {_fmt(p['umbral_t'], 1)}.")
            if cons and cons[0]["desfase"] != 0:
                v, col = self._veredicto(cons[0])
                partes.append(
                    f"<span style='color:{col};'>Todas juntas prefieren otra "
                    f"posición: <b>{cons[0]['desfase']:+d} años</b> "
                    f"({cons[0]['posicion'][0]}–{cons[0]['posicion'][1]}): {v} "
                    f"(separación {_fmt(cons[0]['z_separacion'], 1)}).</span> "
                    "Revisa la datación en el cofechado.")
            elif otras:
                partes.append(f"{len(otras)} referencia(s) calzan mejor en otra "
                              "posición: míralas antes de usarlas.")
        elif cons:
            c = cons[0]
            v, col = self._veredicto(c)
            cab = ({"respaldada": "Posición respaldada",
                    "probable": "Posición probable"}.get(v)
                   or "Sin posición clara; la mejor")
            partes.append(
                f"<span style='color:{col};'><b>{cab}</b>: "
                f"<b>{c['posicion'][0]}–{c['posicion'][1]}</b> "
                f"(desfase {c['desfase']:+d}), t combinada {_fmt(c['t_combinada'], 1)}, "
                f"separación con la siguiente {_fmt(c['z_separacion'], 1)} "
                f"desviaciones; {c['n_sobre_umbral']} referencias con t ≥ "
                f"{_fmt(p['umbral_t'], 1)} ahí.</span>")
            if len(cons) > 1:
                sig = cons[1]
                partes.append(
                    f"Siguiente: {sig['posicion'][0]}–{sig['posicion'][1]} "
                    f"(t combinada {_fmt(sig['t_combinada'], 1)}, "
                    f"{sig['n_sobre_umbral']} con t ≥ {_fmt(p['umbral_t'], 1)}).")
            partes.append(
                f"<span style='color:{color_secundario()}; font-size:10px;'>"
                f"Respaldada: separación ≥ {Z_RESPALDADA:.0f}; probable: ≥ "
                f"{Z_PROBABLE:.0f}. Medido dejando fuera el sitio de cada serie, "
                "con segmentos de 100 y 200 años: 39 de 39 y 8 de 9 correctas; "
                "bajo 2, 9 de 30.</span>")
        self.lbl_resumen.setText("<br>".join(partes))

        con_dist = any(f["distancia_km"] is not None for f in filas)
        cols = ["#", "Referencia", "Series", "Especie"]
        if con_dist:
            cols.append("Distancia")
        cols += ["Posición", "Desfase", "Solape", "r", "t"]
        if fechada:
            cols.append("t en su datación")
        cols += ["Margen", "GLK", "Sin (fuga)"]
        self.tabla.clear()
        self.tabla.setColumnCount(len(cols))
        self.tabla.setHorizontalHeaderLabels(cols)
        self.tabla.setRowCount(len(filas))
        umbral = p["umbral_t"]
        for i, f in enumerate(filas):
            vals = [_item(str(i + 1), i), _item(f["referencia"], alinear=False),
                    _item(str(f["n_series"] or "—")),
                    _item(f["especie"] or "—", alinear=False)]
            if con_dist:
                vals.append(_item(_fmt(f["distancia_km"], 0) + (" km" if f["distancia_km"] is not None else "")))
            vals += [_item(f"{f['posicion'][0]}–{f['posicion'][1]}"),
                     _item(f"{f['desfase']:+d}"), _item(str(f["solape"])),
                     _item(_fmt(f["r"], 3)), _item(_fmt(f["t"]))]
            if fechada:
                vals.append(_item(_fmt(f.get("t_en_0"))))
            vals += [_item(_fmt(f["margen"])), _item(_fmt(f["glk"], 3)),
                     _item(", ".join(f["excluidas"]), alinear=False)]
            t_ref = f.get("t_en_0") if fechada else f["t"]
            destacada = t_ref is not None and np.isfinite(t_ref) and t_ref >= umbral
            for j, it in enumerate(vals):
                if destacada:
                    it.setBackground(QColor(80, 180, 80, 70))
                self.tabla.setItem(i, j, it)
        cab = self.tabla.horizontalHeader()
        cab.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        if filas:
            self.tabla.selectRow(0)
        self._actualizar_botones()

    def _fila(self) -> dict | None:
        if self._res is None:
            return None
        i = self.tabla.currentRow()
        filas = self._res["filas"]
        return filas[i] if 0 <= i < len(filas) else None

    def _actualizar_botones(self, *_):
        f = self._fila()
        self.btn_cargar.setEnabled(f is not None)
        self.btn_aplicar.setEnabled(f is not None and f["desfase"] != 0)
        self.btn_csv.setEnabled(self._res is not None)

    # ── Acciones ───────────────────────────────────────────────────────

    def _cargar_referencia(self):
        f = self._fila()
        if f is None:
            return
        ruta = f.get("ruta")
        panel = self._panel
        try:
            if f["tipo"] == "colección":
                from modulo_codatacion import leer_tucson_multi
                series = leer_tucson_multi(ruta, avisos=[])
                excl = set(f["excluidas"])
                series = {k: v for k, v in series.items() if k not in excl}
                panel._procesar_tucson_como_crono(series, ruta)
            else:
                import pandas as pd
                ext = os.path.splitext(ruta)[1].lower()
                if ext in _mr.EXTENSIONES_DPI:
                    from modulo_codatacion import _leer_cronologia_guardada
                    df, meta = _leer_cronologia_guardada(ruta)
                    col = meta.get("columna_valor") or df.columns[0]
                    s = df[col]
                elif ext == ".crn":
                    s, _ = _mr.leer_crn(ruta)
                else:
                    from modulo_codatacion import leer_formato_compacto
                    s = next(iter(leer_formato_compacto(ruta).values()))["Ancho_mm"]
                df = pd.DataFrame({"Ancho_mm": pd.to_numeric(s, errors="coerce")}).dropna()
                df.index.name = "Anio"
                panel._agregar_crono(f"📚 {f['referencia']}", df, ruta)
                panel.graficar_series()
        except Exception as exc:
            QMessageBox.warning(self, "No se pudo cargar",
                                f"No se pudo cargar {os.path.basename(ruta)}:\n{exc}")
            return
        QMessageBox.information(
            self, "Referencia cargada",
            f"«{f['referencia']}» quedó en la lista de Co-datación como "
            "cronología activa. Márcala junto con la serie para cofechar.")

    def _aplicar_posicion(self):
        f = self._fila()
        if f is None or f["desfase"] == 0:
            return
        nombre = self._res["parametros"]["serie"]
        d = int(f["desfase"])
        cons = next((c for c in self._res["consenso"] if c["desfase"] == d), None)
        texto = (f"Re-datar «{nombre}» {d:+d} años, a {f['posicion'][0]}–"
                 f"{f['posicion'][1]}, según «{f['referencia']}» "
                 f"(t {_fmt(f['t'])}, solape {f['solape']}).")
        if cons is not None:
            v, _ = self._veredicto(cons)
            texto += (f"\n\nCon todas las referencias juntas esa posición queda "
                      f"{v} ({cons['n_sobre_umbral']} referencias con t alta ahí).")
        else:
            texto += ("\n\nOjo: esa posición no está entre las que respaldan las "
                      "referencias juntas.")
        texto += "\n\n¿Aplicar?"
        if QMessageBox.question(self, "Aplicar posición", texto) != \
                QMessageBox.StandardButton.Yes:
            return
        p = self._res["parametros"]
        par = {"referencia": f["referencia"], "archivo_referencia": f.get("ruta"),
               "r": f["r"], "t": f["t"], "solape": f["solape"],
               "margen": f["margen"], "modo": "fechada" if p["fechada"] else "flotante",
               "solape_minimo": p["solape_minimo"], "referencias_comparadas":
               len(self._res["filas"]), "carpeta": p.get("carpeta")}
        if cons is not None:
            par.update({"t_combinada": cons["t_combinada"],
                        "separacion_z": cons["z_separacion"],
                        "referencias_con_t_alta": cons["n_sobre_umbral"]})
        if self._panel.aplicar_desfase_a_serie(
                nombre, d, origen="búsqueda regional de referencias", parametros=par):
            self._limpiar()
            self.lbl_resumen.setText(
                f"«{nombre}» quedó en {f['posicion'][0]}–{f['posicion'][1]}. "
                "Vuelve a buscar para ver la comparación desde ahí.")

    def _exportar(self):
        if self._res is None:
            return
        nombre = self._res["parametros"]["serie"]
        base = "".join(c if c.isalnum() or c in "._-" else "_" for c in nombre)
        ruta, _ = QFileDialog.getSaveFileName(
            self, "Exportar ranking", os.path.join(
                self.txt_carpeta.text() or os.path.expanduser("~"),
                f"referencias_{base}.csv"), "CSV (*.csv)")
        if not ruta:
            return
        if not ruta.lower().endswith(".csv"):
            ruta += ".csv"
        try:
            _mr.exportar_csv(self._res, ruta)
        except OSError as exc:
            QMessageBox.critical(self, "Error", f"No se pudo guardar:\n{exc}")
            return
        QMessageBox.information(self, "Ranking exportado", f"Guardado en:\n{ruta}")
