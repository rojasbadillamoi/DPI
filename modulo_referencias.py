"""
modulo_referencias.py — Búsqueda regional de cronologías de referencia.

Para datar una serie hace falta una referencia que comparta su señal, y no
siempre se sabe cuál. Este módulo compara una serie con todas las
cronologías de una carpeta (archivos .crn, colecciones .rwl/.txt y
cronologías exportadas por DPI) y ordena las referencias por cuánto se le
parecen, en la posición de la serie o en todas las posiciones posibles si la
serie es flotante. Es la idea de CROS25 (Schwartz 2026), una serie contra
muchas referencias, con tres agregados:

  • Todo pasa por la misma estandarización: la receta de COFECHA de DPI
    (spline de 32 años, razón, estabilización de varianza, AR y logaritmo),
    que reproduce la correlación de COFECHA a 0,007. Una colección .rwl se
    vuelve una maestra como la de COFECHA: cada serie estandarizada, llevada
    a media 0 y desviación 1, y promediada con la media robusta.

  • Sin fuga: si la serie o su árbol están dentro de una colección de
    referencia, la maestra de esa colección se arma sin ellos. Si no, la
    serie se correlacionaría en parte consigo misma.

  • Consenso entre referencias: en una serie flotante, la mejor posición
    contra una referencia sola puede ser azar (con cientos de posiciones
    probadas, una t de 3,5 aparece sola). Que varias referencias
    independientes coincidan en la misma posición es lo que la respalda.

Con coordenadas del sitio, además se calcula la distancia a cada referencia y
se puede limitar la búsqueda a un radio. Las coordenadas salen del encabezado
ITRDB del archivo o de una tabla de sitios (por ejemplo, la ficha CSV de
DendroRed: código, latitud, longitud).

La coincidencia estadística es un candidato, no una datación: hay que
confirmarla con el skeleton y la co-datación serie a serie.

No depende de Qt.
"""

from __future__ import annotations

import csv
import datetime
import hashlib
import json
import logging
import math
import os
import re

import numpy as np
import pandas as pd

import modulo_cofecha as _cof
from modulo_codatacion import (
    agrupar_por_arbol, leer_formato_compacto, leer_tucson_multi,
    _cargar_metadatos_cronologia, _leer_cronologia_guardada,
)

logger = logging.getLogger(__name__)

# Cambia si cambia la estandarización: invalida la caché de referencias.
VERSION_RECETA = "cofecha-d134fa4"

EXTENSIONES = (".crn", ".rwl", ".txt")
EXTENSIONES_DPI = (".csv", ".tsv")      # solo si traen los metadatos de DPI

T_UMBRAL_DEFECTO = 3.5     # el de CROS25
SOLAPE_MIN_DEFECTO = 50
MAX_DESFASE_DEFECTO = 10


# ---------------------------------------------------------------------------
# Lectura
# ---------------------------------------------------------------------------

_RE_LATLON = re.compile(r"([+-]?)(\d{2})(\d{2})\s?([+-])(\d{3})(\d{2})")
_RE_ELEV = re.compile(r"(\d{2,4})\s?[mM]\b")


def _cabecera_itrdb(lineas: list[str]) -> dict:
    """Sitio, especie, elevación y coordenadas del encabezado ITRDB.

    La segunda línea del encabezado Tucson trae, en columnas fijas, el país o
    estado, la especie, la elevación y «latitud-longitud» en grados y
    minutos (+3510-11131 es 35°10' N, 111°31' O).
    """
    info: dict = {}
    if len(lineas) < 2:
        return info
    l1, l2 = lineas[0], lineas[1]
    if len(l1) > 9 and l1[6:9].strip() == "1":
        info["sitio"] = l1[9:61].strip() or None
        cod = l1[61:65].strip() if len(l1) > 61 else ""
        if cod:
            info["codigo_especie"] = cod
    if len(l2) > 9 and l2[6:9].strip() == "2":
        info["region"] = l2[9:22].strip() or None
        esp = l2[22:40].strip()
        if esp:
            info["especie"] = esp
        m = _RE_ELEV.search(l2[40:47])
        if m:
            info["elevacion_m"] = int(m.group(1))
        m = _RE_LATLON.search(l2[40:62])
        if m:
            sg_lat, dlat, mlat, sg_lon, dlon, mlon = m.groups()
            lat = int(dlat) + int(mlat) / 60.0
            lon = int(dlon) + int(mlon) / 60.0
            if sg_lat == "-":
                lat = -lat
            if sg_lon == "-":
                lon = -lon
            if abs(lat) <= 90 and abs(lon) <= 180:
                info["lat"], info["lon"] = lat, lon
    return {k: v for k, v in info.items() if v is not None}


def leer_crn(ruta: str) -> tuple[pd.Series, dict]:
    """Lee una cronología Tucson (.crn): índice por año y encabezado.

    Cada línea de datos: ID (6), década (4) y diez pares «índice × 1000 (4) +
    número de series (3)». 9990 es dato faltante. Devuelve el índice
    dividido por 1000.
    """
    with open(ruta, encoding="utf-8", errors="replace") as f:
        lineas = [ln.rstrip("\r\n") for ln in f]
    lineas = [ln for ln in lineas if ln.strip()]
    info = _cabecera_itrdb(lineas)
    valores: dict[int, float] = {}
    for ln in lineas:
        if len(ln) < 17:
            continue
        cab = ln[6:10]
        if not re.fullmatch(r"\s*-?\d+", cab):
            continue
        # Las líneas de encabezado (ID + " 1", " 2", " 3") no son datos:
        # un año de década siempre tiene datos de 7 caracteres después.
        resto = ln[10:]
        if not re.fullmatch(r"[\s\d-]{7,}", resto[: (len(resto) // 7) * 7] or "x"):
            continue
        anio0 = int(cab)
        for k in range(min(10, len(resto) // 7)):
            campo = resto[7 * k: 7 * k + 4]
            try:
                v = int(campo)
            except ValueError:
                continue
            if v == 9990:
                continue
            valores[anio0 + k] = v / 1000.0
    if len(valores) < 10:
        raise ValueError("No se reconoció una cronología Tucson (.crn)")
    s = pd.Series(valores, dtype=float).sort_index()
    s.index.name = "Anio"
    return s, info


def _primeras_lineas(ruta: str, n: int = 3) -> list[str]:
    try:
        with open(ruta, encoding="utf-8", errors="replace") as f:
            out = []
            for ln in f:
                if ln.strip():
                    out.append(ln.rstrip("\r\n"))
                if len(out) >= n:
                    break
            return out
    except OSError:
        return []


def _indices_de_coleccion(series: dict) -> dict[str, pd.Series]:
    out = {}
    for nombre, df in series.items():
        col = df["Ancho_mm"] if isinstance(df, pd.DataFrame) else df
        col = pd.to_numeric(col, errors="coerce").dropna()
        if len(col) < 20:
            continue
        try:
            idx, _ = _cof.estandarizar_serie(col)
        except Exception:
            continue
        idx = idx.dropna()
        if len(idx) >= 20:
            out[str(nombre)] = idx
    return out


def leer_referencia(ruta: str) -> dict | None:
    """Lee un archivo de referencia y lo deja estandarizado.

    Devuelve un dict con `nombre`, `tipo` («cronología» o «colección»),
    `indices` ({serie: índice}) o `cronologia` (índice), y lo que diga el
    encabezado (`especie`, `lat`, `lon`, `elevacion_m`…). None si el
    archivo no es una cronología ni una colección legible.
    """
    ext = os.path.splitext(ruta)[1].lower()
    nombre = os.path.splitext(os.path.basename(ruta))[0]
    base = {"ruta": os.path.abspath(ruta), "nombre": nombre}

    if ext in EXTENSIONES_DPI:
        meta = _cargar_metadatos_cronologia(ruta)
        if not meta:
            return None
        df, meta = _leer_cronologia_guardada(ruta)
        col = meta.get("columna_valor") or df.columns[0]
        s = pd.to_numeric(df[col], errors="coerce").dropna()
        idx, _ = _cof.estandarizar_serie(s)
        ref = dict(base, tipo="cronología", cronologia=idx.dropna(),
                   n_series=int(meta.get("n_series") or 0))
        for k_meta, k_ref in (("latitud", "lat"), ("longitud", "lon"),
                              ("especie", "especie")):
            if meta.get(k_meta) not in (None, ""):
                ref[k_ref] = meta[k_meta]
        return ref

    lineas = _primeras_lineas(ruta, 4)
    if not lineas:
        return None
    texto = "\n".join(lineas)
    info = _cabecera_itrdb(lineas)

    if "=N" in texto and "=I" in texto:
        series = leer_formato_compacto(ruta)
        if len(series) == 1:
            s = next(iter(series.values()))["Ancho_mm"]
            idx, _ = _cof.estandarizar_serie(s)
            return dict(base, tipo="cronología", cronologia=idx.dropna(),
                        n_series=0, **info)
        indices = _indices_de_coleccion(series)
        return (dict(base, tipo="colección", indices=indices,
                     n_series=len(indices), **info) if indices else None)

    if ext == ".crn":
        try:
            s, info_crn = leer_crn(ruta)
            idx, _ = _cof.estandarizar_serie(s)
            info.update(info_crn)
            return dict(base, tipo="cronología", cronologia=idx.dropna(),
                        n_series=0, **info)
        except ValueError:
            pass      # quizás es una colección con extensión .crn

    try:
        # Los avisos del lector (IDs repetidos, etc.) se juntan en vez de
        # imprimirse: aquí se leen decenas de archivos ajenos de una vez.
        series = leer_tucson_multi(ruta, avisos=[])
    except Exception:
        return None
    indices = _indices_de_coleccion(series)
    if not indices:
        return None
    return dict(base, tipo="colección", indices=indices,
                n_series=len(indices), **info)


# ---------------------------------------------------------------------------
# Caché
# ---------------------------------------------------------------------------

def carpeta_cache() -> str:
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") \
            or os.path.expanduser("~")
    else:
        base = (os.environ.get("XDG_CACHE_HOME")
                or os.path.join(os.path.expanduser("~"), ".cache"))
    return os.path.join(base, "moicedrus-dpi", "referencias")


def _clave_cache(ruta: str) -> str | None:
    try:
        st = os.stat(ruta)
    except OSError:
        return None
    txt = f"{os.path.abspath(ruta)}|{st.st_mtime_ns}|{st.st_size}|{VERSION_RECETA}"
    return hashlib.sha1(txt.encode("utf-8")).hexdigest()


def _a_json(ref: dict) -> dict:
    out = {k: v for k, v in ref.items() if k not in ("indices", "cronologia")}
    if "indices" in ref:
        out["indices"] = {k: [int(v.index[0]), int(v.index[-1]),
                              [None if not np.isfinite(x) else round(float(x), 5)
                               for x in v.reindex(range(int(v.index[0]),
                                                        int(v.index[-1]) + 1))]]
                          for k, v in ref["indices"].items()}
    if "cronologia" in ref:
        v = ref["cronologia"]
        out["cronologia"] = [int(v.index[0]), int(v.index[-1]),
                             [None if not np.isfinite(x) else round(float(x), 5)
                              for x in v.reindex(range(int(v.index[0]),
                                                       int(v.index[-1]) + 1))]]
    return out


def _serie_json(t) -> pd.Series:
    ini, fin, vals = t
    s = pd.Series([np.nan if x is None else x for x in vals],
                  index=range(int(ini), int(fin) + 1), dtype=float)
    return s.dropna()


def _de_json(d: dict) -> dict:
    ref = {k: v for k, v in d.items() if k not in ("indices", "cronologia")}
    if "indices" in d:
        ref["indices"] = {k: _serie_json(t) for k, t in d["indices"].items()}
    if "cronologia" in d:
        ref["cronologia"] = _serie_json(d["cronologia"])
    return ref


class Biblioteca:
    """Las referencias de una carpeta, estandarizadas una vez y guardadas en
    caché (en disco, por ruta, fecha y tamaño del archivo: si el archivo
    cambia, se vuelve a leer)."""

    def __init__(self, usar_cache_disco: bool = True):
        self._memoria: dict[str, dict] = {}
        self._disco = usar_cache_disco
        self.no_legibles: list[str] = []

    @staticmethod
    def archivos(carpeta: str, subcarpetas: bool = True) -> list[str]:
        rutas = []
        if subcarpetas:
            for raiz, dirs, nombres in os.walk(carpeta):
                dirs[:] = [d for d in dirs if not d.startswith(".")]
                for n in nombres:
                    rutas.append(os.path.join(raiz, n))
        else:
            rutas = [os.path.join(carpeta, n) for n in os.listdir(carpeta)]
        out = []
        for r in sorted(rutas):
            ext = os.path.splitext(r)[1].lower()
            if os.path.basename(r).startswith("."):
                continue
            if ext in EXTENSIONES or ext in EXTENSIONES_DPI:
                out.append(r)
        return out

    def leer(self, ruta: str) -> dict | None:
        clave = _clave_cache(ruta)
        if clave is None:
            return None
        if clave in self._memoria:
            return self._memoria[clave]
        archivo_cache = os.path.join(carpeta_cache(), clave + ".json")
        ref = None
        if self._disco and os.path.exists(archivo_cache):
            try:
                with open(archivo_cache, encoding="utf-8") as f:
                    d = json.load(f)
                ref = None if d.get("ilegible") else _de_json(d)
                if ref is None:
                    self.no_legibles.append(ruta)
                    self._memoria[clave] = None
                    return None
            except (OSError, ValueError, KeyError, TypeError):
                ref = None
        if ref is None:
            try:
                ref = leer_referencia(ruta)
            except Exception:
                logger.debug("No se pudo leer %s", ruta, exc_info=True)
                ref = None
            if self._disco:
                try:
                    os.makedirs(carpeta_cache(), exist_ok=True)
                    with open(archivo_cache, "w", encoding="utf-8") as f:
                        json.dump(_a_json(ref) if ref else {"ilegible": True}, f)
                except OSError:
                    pass
            if ref is None:
                self.no_legibles.append(ruta)
        self._memoria[clave] = ref
        return ref

    def cargar(self, carpeta: str, subcarpetas: bool = True,
               progreso=None) -> list[dict]:
        """Lee todas las referencias de la carpeta. `progreso(i, n, ruta)`
        puede devolver False para cancelar."""
        self.no_legibles = []
        rutas = self.archivos(carpeta, subcarpetas)
        refs = []
        for i, r in enumerate(rutas):
            if progreso is not None and progreso(i, len(rutas), r) is False:
                break
            ref = self.leer(r)
            if ref is not None:
                refs.append(ref)
        return refs


# ---------------------------------------------------------------------------
# Coordenadas
# ---------------------------------------------------------------------------

def distancia_km(lat1, lon1, lat2, lon2) -> float:
    """Distancia sobre la esfera (haversine, radio 6371 km)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0 * math.asin(min(1.0, math.sqrt(a)))


def _num(x) -> float | None:
    try:
        v = float(str(x).replace(",", "."))
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def leer_tabla_sitios(ruta: str) -> dict[str, dict]:
    """Coordenadas por código de sitio o nombre de archivo.

    Acepta CSV con coma, punto y coma o tabulador, y reconoce columnas como
    codigo/archivo/sitio, latitud/lat, longitud/lon, especie, altitud. La
    ficha que DPI exporta para DendroRed sirve tal cual. La clave queda en
    minúsculas, sin extensión.
    """
    with open(ruta, encoding="utf-8-sig", errors="replace") as f:
        muestra = f.read(4096)
        f.seek(0)
        try:
            dialecto = csv.Sniffer().sniff(muestra, delimiters=",;\t")
        except csv.Error:
            dialecto = csv.excel
        filas = list(csv.DictReader(f, dialect=dialecto))
    if not filas:
        return {}

    def _col(*nombres):
        cab = {c.strip().lower(): c for c in filas[0].keys() if c}
        for n in nombres:
            if n in cab:
                return cab[n]
        return None

    c_cod = _col("codigo", "código", "archivo", "file", "site", "sitio", "id", "code")
    c_lat = _col("latitud", "lat", "latitude")
    c_lon = _col("longitud", "lon", "lng", "long", "longitude")
    c_esp = _col("especie", "species", "spp")
    c_alt = _col("altitud_m", "altitud", "elevacion", "elevación", "elevation", "elev")
    if not (c_cod and c_lat and c_lon):
        raise ValueError("La tabla necesita columnas de código, latitud y longitud.")
    out = {}
    for f_ in filas:
        cod = str(f_.get(c_cod) or "").strip()
        lat, lon = _num(f_.get(c_lat)), _num(f_.get(c_lon))
        if not cod or lat is None or lon is None:
            continue
        d = {"lat": lat, "lon": lon}
        if c_esp and (f_.get(c_esp) or "").strip():
            d["especie"] = f_[c_esp].strip()
        if c_alt and _num(f_.get(c_alt)) is not None:
            d["elevacion_m"] = _num(f_.get(c_alt))
        out[os.path.splitext(cod)[0].lower()] = d
    return out


def completar_coordenadas(refs: list[dict], sitios: dict[str, dict]) -> int:
    """Pone las coordenadas de la tabla en las referencias que coinciden por
    nombre de archivo (o su prefijo de sitio, p. ej. ACI10 → ACI). La tabla
    manda sobre el encabezado. Devuelve cuántas se completaron."""
    n = 0
    for ref in refs:
        nom = ref["nombre"].lower()
        cand = [nom, re.sub(r"[\d_\-]+$", "", nom)]
        for c in cand:
            if c and c in sitios:
                ref.update(sitios[c])
                n += 1
                break
    return n


# ---------------------------------------------------------------------------
# Búsqueda
# ---------------------------------------------------------------------------

def _maestra(indices: dict[str, pd.Series]) -> pd.Series:
    """Maestra como la de COFECHA: series a media 0 y desviación 1,
    promediadas con la media robusta."""
    df = pd.DataFrame(indices)
    if df.empty:
        return pd.Series(dtype=float)
    mat = _cof._normalizar_columnas(df.to_numpy(dtype=float))
    v = _cof._biweight(mat)
    return pd.Series(v, index=df.index).dropna()


def _misma_serie(a: pd.Series, b: pd.Series) -> bool:
    """¿Es la misma madera? Valores iguales, o correlación ≥ 0,95 en 30 años
    o más: un tramo de una serie, estandarizado por separado, ya no da los
    mismos índices que la serie entera, pero sigue casi perfectamente
    correlacionado. Dos árboles distintos no llegan a eso."""
    comunes = a.index.intersection(b.index)
    if len(comunes) < 20:
        return False
    x = a.loc[comunes].to_numpy(dtype=float)
    y = b.loc[comunes].to_numpy(dtype=float)
    m = np.isfinite(x) & np.isfinite(y)
    x, y = x[m], y[m]
    if x.size < 20:
        return False
    if np.mean(np.abs(x - y) < 1e-4) > 0.9:
        return True
    if x.size >= 30 and np.std(x) > 0 and np.std(y) > 0:
        return bool(np.corrcoef(x, y)[0, 1] >= 0.95)
    return False


def _por_desfase(s_anios, s_vals, r_ini, r_vals, desfases, min_solape):
    """r, n y t de Student en cada desfase (la serie corrida `d` años)."""
    out_r = np.full(len(desfases), np.nan)
    out_n = np.zeros(len(desfases), dtype=int)
    nr = len(r_vals)
    for k, d in enumerate(desfases):
        pos = s_anios + d - r_ini
        ok = (pos >= 0) & (pos < nr)
        if ok.sum() < min_solape:
            continue
        a = s_vals[ok]
        b = r_vals[pos[ok]]
        m = np.isfinite(a) & np.isfinite(b)
        n = int(m.sum())
        if n < min_solape:
            continue
        a, b = a[m], b[m]
        a = a - a.mean()
        b = b - b.mean()
        den = math.sqrt(float((a * a).sum()) * float((b * b).sum()))
        if den <= 0:
            continue
        out_r[k] = float((a * b).sum()) / den
        out_n[k] = n
    with np.errstate(divide="ignore", invalid="ignore"):
        t = out_r * np.sqrt(np.maximum(out_n - 2, 0)) / np.sqrt(1 - out_r ** 2)
    return out_r, out_n, t


def _glk(a: np.ndarray, b: np.ndarray) -> float:
    da, db = np.sign(np.diff(a)), np.sign(np.diff(b))
    if len(da) == 0:
        return float("nan")
    return float(1.0 - np.sum(np.abs(da - db)) / (2.0 * len(da)))


def _combinar(curvas, s_ini: int, s_fin: int, umbral_t: float,
              n_mostrar: int = 10) -> list[dict]:
    """Posiciones de la serie según todas las referencias juntas.

    En cada desfase se suman las t de las referencias que tienen solape ahí y
    se divide por la raíz de cuántas son (Stouffer): si ninguna comparte
    señal con la serie, el resultado se comporta como una t sola; si varias
    la comparten, sus t se acumulan. Así cuenta toda la evidencia, no solo el
    mejor puesto de cada referencia, que con cientos de posiciones probadas
    sale alto por azar.

    Cada posición lleva la t combinada, cuántas referencias aportan, cuántas
    superan el umbral ahí y la separación con la siguiente posición.
    """
    if not curvas:
        return []
    lo = min(int(d[0]) for _, d, _ in curvas)
    hi = max(int(d[-1]) for _, d, _ in curvas)
    suma = np.zeros(hi - lo + 1)
    cuenta = np.zeros(hi - lo + 1)
    sobre: dict[int, list] = {}
    for nombre, d, t in curvas:
        ok = np.isfinite(t)
        np.add.at(suma, d[ok] - lo, t[ok])
        np.add.at(cuenta, d[ok] - lo, 1)
        for dd, tv in zip(d[ok & (t >= umbral_t)], t[ok & (t >= umbral_t)]):
            sobre.setdefault(int(dd), []).append((nombre, float(tv)))
    with np.errstate(invalid="ignore", divide="ignore"):
        comb = np.where(cuenta > 0, suma / np.sqrt(cuenta), np.nan)
    orden = np.argsort(-np.nan_to_num(comb, nan=-np.inf))
    validos = [int(i) for i in orden if np.isfinite(comb[i])]
    # La escala de la t combinada no es la de una t sola: las referencias de
    # una región comparten señal, así que en una posición equivocada tienden a
    # equivocarse juntas y la suma se infla. Se mide en cada búsqueda, con
    # todas las posiciones probadas (casi todas falsas): z = cuántas
    # desviaciones sobre la media de esas posiciones.
    vals = comb[np.isfinite(comb)]
    if vals.size >= 20:
        med = float(np.median(vals))
        sd = float(1.4826 * np.median(np.abs(vals - med))) or float(np.std(vals))
    else:
        med, sd = 0.0, float("nan")
    out = []
    for j, i in enumerate(validos[:n_mostrar]):
        d = lo + i
        sig = comb[validos[j + 1]] if j + 1 < len(validos) else np.nan
        refs = sorted(sobre.get(d, []), key=lambda x: -x[1])
        out.append({
            "desfase": d, "posicion": [s_ini + d, s_fin + d],
            "t_combinada": float(comb[i]),
            "n_referencias": int(cuenta[i]),
            "n_sobre_umbral": len(refs),
            "referencias": [n for n, _ in refs],
            "separacion": float(comb[i] - sig) if np.isfinite(sig) else float("nan"),
            "z": float((comb[i] - med) / sd) if sd and np.isfinite(sd) else float("nan"),
            "z_separacion": (float((comb[i] - sig) / sd)
                             if sd and np.isfinite(sd) and np.isfinite(sig)
                             else float("nan")),
        })
    return out


def buscar(serie_mm: pd.Series, referencias: list[dict], *,
           nombre_serie: str = "", fechada: bool = True,
           max_desfase: int = MAX_DESFASE_DEFECTO,
           min_solape: int = SOLAPE_MIN_DEFECTO,
           umbral_t: float = T_UMBRAL_DEFECTO,
           sitio: tuple[float, float] | None = None,
           radio_km: float | None = None,
           incluir_sin_coordenadas: bool = True,
           anio_max: int | None = None) -> dict:
    """Compara la serie con cada referencia y las ordena.

    Con `fechada=True` se prueban los desfases −max..+max alrededor de la
    datación actual y se informa además la t en la datación actual (desfase
    0). Con `fechada=False` se prueban todas las posiciones con al menos
    `min_solape` años en común que no terminen después de `anio_max` (por
    omisión, el año en curso: una madera no puede tener anillos futuros).

    Devuelve {"filas": [...], "consenso": [...], "parametros": {...},
    "descartadas": {...}}. `consenso` son las mejores posiciones según todas
    las referencias juntas (ver `_combinar`). Cada fila: referencia, tipo, especie, distancia,
    desfase, posición, solape, r, t, GLK, t en 0 (si fechada), margen (la
    mejor t menos la mejor t en otra posición), y las series excluidas por
    ser la propia serie o su árbol.
    """
    s = pd.to_numeric(serie_mm, errors="coerce").dropna()
    idx, _orden = _cof.estandarizar_serie(s)
    idx = idx.dropna()
    if len(idx) < min_solape:
        raise ValueError(f"La serie tiene {len(idx)} años útiles; el solape "
                         f"mínimo es {min_solape}.")
    s_anios = idx.index.to_numpy(np.int64)
    s_vals = idx.to_numpy(dtype=float)
    s_ini, s_fin = int(s_anios.min()), int(s_anios.max())
    if anio_max is None:
        anio_max = datetime.date.today().year

    arbol = None
    if nombre_serie:
        try:
            arbol = agrupar_por_arbol([nombre_serie]).get(nombre_serie)
        except Exception:
            arbol = None

    filas = []
    curvas = []          # (desfases, t) de cada referencia, para combinarlas
    descartadas = {"lejos": 0, "sin_coordenadas": 0, "sin_solape": 0}
    for ref in referencias:
        dist = None
        if sitio is not None and ref.get("lat") is not None and ref.get("lon") is not None:
            dist = distancia_km(sitio[0], sitio[1], float(ref["lat"]), float(ref["lon"]))
        if sitio is not None and radio_km:
            if dist is None and not incluir_sin_coordenadas:
                descartadas["sin_coordenadas"] += 1
                continue
            if dist is not None and dist > radio_km:
                descartadas["lejos"] += 1
                continue

        excluidas = []
        if ref.get("tipo") == "colección":
            ind = ref.get("indices") or {}
            arboles = {}
            if arbol is not None:
                try:
                    arboles = agrupar_por_arbol(list(ind))
                except Exception:
                    arboles = {}
            excluidas = [k for k, v in ind.items()
                         if k == nombre_serie
                         or (arbol is not None and arboles.get(k) == arbol)
                         or _misma_serie(v, idx)]
            usar = {k: v for k, v in ind.items() if k not in excluidas}
            if not usar:
                descartadas["sin_solape"] += 1
                continue
            maestra = _maestra(usar)
            n_series = len(usar)
        else:
            maestra = ref.get("cronologia")
            n_series = ref.get("n_series") or 0
            if maestra is not None and _misma_serie(maestra, idx):
                excluidas = ["(es la misma serie)"]
                descartadas["sin_solape"] += 1
                continue
        if maestra is None or len(maestra) < min_solape:
            descartadas["sin_solape"] += 1
            continue

        def _evaluar(maestra):
            r_ini = int(maestra.index.min())
            r_fin = int(maestra.index.max())
            r_vals = maestra.reindex(range(r_ini, r_fin + 1)).to_numpy(dtype=float)
            if fechada:
                desfases = np.arange(-max_desfase, max_desfase + 1)
            else:
                desfases = np.arange(r_ini - s_fin + min_solape - 1,
                                     min(r_fin - s_ini - min_solape + 2,
                                         anio_max - s_fin + 1))
            if len(desfases) == 0:
                return None
            rr, nn, tt = _por_desfase(s_anios, s_vals, r_ini, r_vals,
                                      desfases, min_solape)
            if not np.isfinite(tt).any():
                return None
            return r_ini, r_fin, r_vals, desfases, rr, nn, tt

        ev = _evaluar(maestra)
        # Una serie flotante no calza por año con su copia en la colección,
        # así que la identidad se revisa también en su mejor posición: si
        # ahí hay una serie idéntica, se saca (con su árbol) y se repite.
        if ev is not None and ref.get("tipo") == "colección":
            d0 = int(ev[3][int(np.nanargmax(ev[6]))])
            corrida = pd.Series(s_vals, index=s_anios + d0)
            iguales = [k for k, v in usar.items() if _misma_serie(v, corrida)]
            if iguales:
                try:
                    arb = agrupar_por_arbol(list(usar))
                    arb_ig = {arb.get(k) for k in iguales}
                    iguales = [k for k in usar if k in iguales
                               or arb.get(k) in arb_ig]
                except Exception:
                    pass
                excluidas = excluidas + iguales
                usar = {k: v for k, v in usar.items() if k not in iguales}
                maestra = _maestra(usar) if usar else None
                n_series = len(usar)
                ev = (_evaluar(maestra) if maestra is not None
                      and len(maestra) >= min_solape else None)
        if ev is None:
            descartadas["sin_solape"] += 1
            continue
        r_ini, r_fin, r_vals, desfases, rr, nn, tt = ev
        curvas.append((ref["nombre"], desfases, tt))
        k = int(np.nanargmax(tt))
        d_best = int(desfases[k])
        otros = np.delete(tt, k)
        t2 = float(np.nanmax(otros)) if np.isfinite(otros).any() else float("nan")
        pos = s_anios + d_best - r_ini
        ok = (pos >= 0) & (pos < len(r_vals))
        a, b = s_vals[ok], r_vals[pos[ok]]
        m = np.isfinite(a) & np.isfinite(b)
        fila = {
            "referencia": ref["nombre"], "ruta": ref.get("ruta"),
            "tipo": ref.get("tipo"), "n_series": n_series,
            "especie": ref.get("especie") or ref.get("codigo_especie") or "",
            "sitio": ref.get("sitio") or "",
            "lat": ref.get("lat"), "lon": ref.get("lon"),
            "distancia_km": dist,
            "rango_referencia": [r_ini, r_fin],
            "desfase": d_best,
            "posicion": [s_ini + d_best, s_fin + d_best],
            "solape": int(nn[k]), "r": float(rr[k]), "t": float(tt[k]),
            "glk": _glk(a[m], b[m]) if m.sum() > 2 else float("nan"),
            "t_segunda": t2,
            "margen": float(tt[k] - t2) if np.isfinite(t2) else float("nan"),
            "excluidas": excluidas,
        }
        if fechada:
            k0 = int(np.where(desfases == 0)[0][0])
            fila["t_en_0"] = float(tt[k0]) if np.isfinite(tt[k0]) else float("nan")
            fila["r_en_0"] = float(rr[k0]) if np.isfinite(rr[k0]) else float("nan")
        filas.append(fila)

    clave = (lambda f: -(f["t_en_0"] if np.isfinite(f.get("t_en_0", np.nan))
                         else -np.inf)) if fechada else (lambda f: -f["t"])
    filas.sort(key=clave)

    consenso = _combinar(curvas, s_ini, s_fin, umbral_t)

    return {
        "filas": filas, "consenso": consenso, "descartadas": descartadas,
        "parametros": {
            "serie": nombre_serie, "anios_serie": [s_ini, s_fin],
            "fechada": fechada, "max_desfase": max_desfase if fechada else None,
            "anio_max": None if fechada else anio_max,
            "solape_minimo": min_solape, "umbral_t": umbral_t,
            "sitio": list(sitio) if sitio else None, "radio_km": radio_km,
            "referencias_comparadas": len(filas),
            "estandarizacion": "COFECHA (spline 32, AR, log); maestra de "
                               "series normalizadas y media robusta",
        },
    }


def exportar_csv(resultado: dict, ruta: str) -> None:
    """Ranking a CSV (punto y coma, UTF-8 con BOM)."""
    cols = ["puesto", "referencia", "tipo", "series", "especie", "distancia_km",
            "desfase", "posicion", "solape", "r", "t", "t_en_0", "margen",
            "glk", "excluidas", "ruta"]
    with open(ruta, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        p = resultado.get("parametros", {})
        w.writerow([f"# serie {p.get('serie')} ({p.get('anios_serie')}); "
                    f"{'fechada ±' + str(p.get('max_desfase')) if p.get('fechada') else 'flotante'}; "
                    f"solape ≥ {p.get('solape_minimo')}; t ≥ {p.get('umbral_t')}"])
        w.writerow(cols)

        def _f(x, nd=3):
            if x is None:
                return ""
            if isinstance(x, float):
                return "" if not np.isfinite(x) else f"{x:.{nd}f}".replace(".", ",")
            return str(x)
        for i, fi in enumerate(resultado.get("filas", []), 1):
            w.writerow([i, fi["referencia"], fi["tipo"], fi["n_series"],
                        fi["especie"], _f(fi["distancia_km"], 0), fi["desfase"],
                        f"{fi['posicion'][0]}–{fi['posicion'][1]}", fi["solape"],
                        _f(fi["r"]), _f(fi["t"], 2), _f(fi.get("t_en_0"), 2),
                        _f(fi["margen"], 2), _f(fi["glk"]),
                        ", ".join(fi["excluidas"]), fi["ruta"]])
