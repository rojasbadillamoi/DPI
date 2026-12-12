# -*- coding: utf-8 -*-
"""Ficha de una cronología para importarla en DendroRed.

DendroRed (https://dendrored.github.io) es el catálogo colaborativo de sitios
y cronologías dendrocronológicas de Chile. No guarda las series sino los datos
de cada cronología: período, árboles, estadísticos, responsable y autores. Se
carga desde su pestaña «Importar», con una cuenta aprobada, y el importador
acepta un CSV con las columnas de su `plantilla_importacion.csv`. Este módulo
arma ese CSV a partir de lo que DPI ya calculó.

Se sube desde la página y no directo desde DPI a propósito: el importador de
DendroRed valida cada fila, avisa de sitios duplicados y registra la
importación para poder deshacerla. Hacerlo desde acá obligaría a iniciar
sesión en DPI y a repetir todo eso en Python.

Quien cofechó va en `autores`, que es lo que DendroRed entiende por autor: la
persona que decidió qué series quedan y cómo se corrigieron. La fecha de esa
última revisión va en `ultima_revision` (migración 0.5 de DendroRed).
"""
from __future__ import annotations

import csv
import datetime
import os

import numpy as np
import pandas as pd

URL_DENDRORED = "https://dendrored.github.io/"
URL_IMPORTAR = URL_DENDRORED + "#importar"

# Mismas columnas y en el mismo orden que plantilla_importacion.csv de
# DendroRed, para que el importador las asigne solas.
COLUMNAS = [
    "codigo", "nombre", "region", "comuna", "latitud", "longitud",
    "altitud_m", "ambiente", "laboratorio", "especie", "parametro",
    "anio_inicio", "anio_fin", "anio_eps_085", "anio_muestreo",
    "ultima_revision", "n_arboles", "n_radios", "intercorrelacion",
    "sensibilidad_media", "rbar", "eps", "estandarizacion", "disponibilidad",
    "enlace_serie", "doi", "cita", "laboratorio_crono", "responsable",
    "autores", "notas",
]

# Valores que el importador de DendroRed reconoce.
PARAMETROS = ["ancho total", "madera temprana", "madera tardía",
              "densidad máxima", "anatomía", "isótopos", "otro"]
DISPONIBILIDAD = ["a pedido", "no disponible", "ITRDB", "repositorio"]


def fecha_de_archivo(ruta: str) -> datetime.date | None:
    """Fecha de la última modificación de un archivo de series.

    Es la mejor aproximación automática a «cuándo se trabajó por última vez»
    en esas series: cada corrección del cofechado termina guardándose.
    """
    try:
        return datetime.date.fromtimestamp(os.path.getmtime(ruta))
    except OSError:
        return None


def estadisticos_cofecha(series_mm: dict) -> tuple[float, float]:
    """Intercorrelación y sensibilidad media, calculadas como COFECHA.

    Son las dos cifras que se informan siempre de una cronología, y DendroRed
    las espera con ese significado: la correlación media de cada serie con
    el maestro formado por las demás, por segmentos de 50 años con avance de
    25, y la sensibilidad media de las series. Devuelve NaN si no alcanza.
    """
    import modulo_cofecha as _cof
    series = {k: pd.to_numeric(v, errors="coerce").dropna()
              for k, v in series_mm.items()}
    series = {k: v for k, v in series.items() if len(v) >= 10}
    if len(series) < 2:
        return float("nan"), float("nan")
    res = _cof.analizar_coleccion(series)
    return (float(res.get("intercorrelacion", np.nan)),
            float(res.get("sensibilidad_media", np.nan)))


def primer_anio_eps(eps_movil) -> int | None:
    """Primer año con EPS móvil ≥ 0,85, el mismo que muestra la pestaña."""
    if eps_movil is None:
        return None
    try:
        eps = pd.to_numeric(pd.Series(eps_movil), errors="coerce").dropna()
    except Exception:
        return None
    ok = eps[eps >= 0.85]
    return int(ok.index.min()) if not ok.empty else None


def texto_estandarizacion(meta: dict) -> str:
    metodo = meta.get("metodo_estandarizacion") or ""
    tipo = meta.get("tipo_cronologia") or ""
    agregacion = meta.get("agregacion") or ""
    detalle = ", ".join(x for x in (tipo, agregacion) if x)
    return f"{metodo} ({detalle})" if metodo and detalle else metodo or detalle


def armar_ficha(meta: dict, cronologia: pd.DataFrame, eps_movil=None,
                intercorrelacion: float = float("nan"),
                sensibilidad: float = float("nan"),
                datos: dict | None = None) -> dict:
    """Una fila de la ficha, con las columnas de DendroRed.

    `datos` trae lo que solo sabe el usuario —código y nombre del sitio, sus
    coordenadas si todavía no está en DendroRed, especie, responsable,
    autores, laboratorio, disponibilidad, notas—; lo demás sale de la
    cronología. Un sitio ya registrado no necesita coordenadas. Los campos vacíos quedan vacíos: DendroRed
    no deduce un dato de otro y esta ficha tampoco.
    """
    datos = dict(datos or {})
    fila = {c: "" for c in COLUMNAS}

    def _num(v, dec=3):
        try:
            v = float(v)
        except (TypeError, ValueError):
            return ""
        return f"{v:.{dec}f}" if np.isfinite(v) else ""

    serie = None
    if cronologia is not None and not cronologia.empty:
        col = meta.get("columna_valor")
        col = col if col in cronologia.columns else cronologia.columns[0]
        serie = pd.to_numeric(cronologia[col], errors="coerce").dropna()
    if serie is not None and not serie.empty:
        fila["anio_inicio"] = str(int(serie.index.min()))
        fila["anio_fin"] = str(int(serie.index.max()))
        anio_eps = primer_anio_eps(eps_movil)
        if anio_eps is not None and serie.index.min() <= anio_eps <= serie.index.max():
            fila["anio_eps_085"] = str(anio_eps)

    info = meta.get("rbar_arboles") or {}
    n_arb = int(info.get("n_arboles", 0) or 0)
    n_rad = int(meta.get("n_series", 0) or 0)
    if n_arb > 0:
        fila["n_arboles"] = str(n_arb)
    if n_rad > 0:
        fila["n_radios"] = str(n_rad)
    fila["intercorrelacion"] = _num(intercorrelacion)
    fila["sensibilidad_media"] = _num(sensibilidad)
    fila["rbar"] = _num(meta.get("Rbar"))
    fila["eps"] = _num(meta.get("EPS"))
    fila["estandarizacion"] = texto_estandarizacion(meta)

    revision = meta.get("ultima_revision") or ""
    if isinstance(revision, (datetime.date, datetime.datetime)):
        revision = revision.strftime("%Y-%m-%d")
    fila["ultima_revision"] = str(revision)
    if meta.get("cofechado_por") and not datos.get("autores"):
        datos["autores"] = meta["cofechado_por"]

    for clave in ("codigo", "nombre", "latitud", "longitud", "especie",
                  "parametro", "anio_muestreo",
                  "laboratorio_crono", "responsable", "autores",
                  "disponibilidad", "notas"):
        valor = datos.get(clave)
        if valor not in (None, ""):
            fila[clave] = str(valor).strip()
    fila["codigo"] = fila["codigo"].upper()
    return fila


def escribir_ficha(filas, ruta: str) -> str:
    """Escribe el CSV que se sube en la pestaña «Importar» de DendroRed."""
    if isinstance(filas, dict):
        filas = [filas]
    with open(ruta, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNAS, lineterminator="\n")
        w.writeheader()
        for fila in filas:
            w.writerow({c: fila.get(c, "") for c in COLUMNAS})
    return ruta
