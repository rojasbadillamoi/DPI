"""
modulo_historial.py — Historial auditable de la co-datación.

Cuando una serie se corrige, lo que queda en disco es la serie corregida y
nada más: no queda escrito qué anillo se insertó, con qué referencia, a
partir de qué sugerencia ni con qué parámetros. Este módulo lleva ese registro.

Cada cambio que DPI hace a una serie queda como un evento con:

  • qué se hizo (insertar, eliminar, re-datar, editar…) y en qué años;
  • desde qué herramienta (sugerencias del cofechado, editor de anillos,
    tabla de desfases, skeleton…);
  • los parámetros que produjeron la decisión (referencia, ventana,
    anclaje, r antes y después, criterio de orden de las candidatas…);
  • cómo quedó la serie: rango de años, número de anillos y una huella
    (SHA-256 abreviado) de años y valores.

La serie tal como se cargó se guarda entera, junto a la ruta y la huella del
archivo de origen: así el original se puede conservar o, si el archivo sigue
existiendo, verificar que es el mismo.

Las huellas encadenan los eventos. El estado «antes» de cada evento tiene que
ser igual al «después» del anterior de la misma serie; si no lo es, la serie
cambió por un camino que el historial no vio, y eso queda anotado como
«cambio sin registrar» en vez de pasar en silencio.

El historial se escribe a medida que ocurre en un archivo JSON Lines de la
sesión (una línea por evento; solo se agrega, nunca se reescribe), así que un
cierre inesperado no lo pierde. Se exporta a CSV para leerlo y a JSON completo,
con los valores originales y actuales de cada serie.

No depende de Qt, para poder probarlo sin interfaz.
"""

from __future__ import annotations

import csv
import datetime
import hashlib
import json
import logging
import os
import platform
import sys

import numpy as np
import pandas as pd

import json_seguro as _js
from constantes import VERSION

logger = logging.getLogger(__name__)


# Operaciones que se registran. La clave va al archivo (estable entre
# versiones); el rótulo es lo que se lee en la tabla y en el CSV.
OPERACIONES = {
    "cargar": "Cargada",
    "generar": "Cronología generada",
    "quitar": "Quitada de la lista",
    "corregir": "Corrección sugerida aplicada",
    "insertar": "Anillo insertado",
    "eliminar": "Anillo eliminado",
    "editar": "Editada en el editor de anillos",
    "desfase": "Re-datada (desfase)",
    "mover": "Movida con − / +",
    "anio_base": "Año base cambiado",
    "restaurar": "Restaurada",
    "skeleton": "Cambios aplicados desde el skeleton",
    "sin_registrar": "Cambio sin registrar",
}


def carpeta_historial() -> str:
    """Carpeta donde quedan los archivos de sesión, según cada sistema.

    En Linux sigue XDG (los datos van en ~/.local/share, no en ~/.config, que
    es para la configuración). En Windows va junto a la configuración de DPI.
    """
    if os.name == "nt":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    else:
        base = (os.environ.get("XDG_DATA_HOME")
                or os.path.join(os.path.expanduser("~"), ".local", "share"))
    return os.path.join(base, "moicedrus-dpi", "historial")


def _ahora() -> str:
    """Fecha y hora local con su desfase horario, al segundo."""
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def _anios_valores(df) -> tuple[np.ndarray, np.ndarray]:
    if df is None or len(df) == 0:
        return np.array([], dtype=np.int64), np.array([], dtype=float)
    d = df.sort_index()
    col = "Ancho_mm" if "Ancho_mm" in d.columns else d.columns[0]
    anios = d.index.to_numpy(dtype=np.int64)
    vals = pd.to_numeric(d[col], errors="coerce").to_numpy(dtype=float)
    return anios, vals


def huella(df) -> str:
    """SHA-256 abreviado de años y valores de una serie.

    Los valores se redondean a seis decimales (un micrómetro si son mm) para
    que una lectura y escritura del mismo dato dé la misma huella.
    """
    anios, vals = _anios_valores(df)
    h = hashlib.sha256()
    h.update(anios.astype("<i8").tobytes())
    v = np.where(np.isfinite(vals), np.round(vals, 6), np.nan)
    h.update(v.astype("<f8").tobytes())
    return h.hexdigest()[:16]


def estado(df) -> dict:
    """Rango, número de anillos y huella de una serie."""
    anios, _ = _anios_valores(df)
    if anios.size == 0:
        return {"rango": None, "n": 0, "huella": huella(df)}
    return {"rango": [int(anios.min()), int(anios.max())],
            "n": int(anios.size), "huella": huella(df)}


def valores(df) -> dict:
    """La serie completa en forma que JSON pueda guardar."""
    anios, vals = _anios_valores(df)
    return {"anios": [int(a) for a in anios],
            "valores": [float(v) if np.isfinite(v) else None for v in vals]}


def huella_archivo(ruta: str) -> str | None:
    """SHA-256 completo de un archivo, o None si no se puede leer."""
    try:
        h = hashlib.sha256()
        with open(ruta, "rb") as f:
            for bloque in iter(lambda: f.read(1 << 20), b""):
                h.update(bloque)
        return h.hexdigest()
    except OSError:
        return None


def _texto_rango(r) -> str:
    return f"{r[0]}–{r[1]}" if r else ""


def _texto_parametros(p: dict | None) -> str:
    if not p:
        return ""
    partes = []
    for k, v in p.items():
        if isinstance(v, float):
            v = f"{v:.4f}".rstrip("0").rstrip(".") if np.isfinite(v) else "—"
        elif isinstance(v, (list, tuple)):
            v = ", ".join(str(x) for x in v)
        partes.append(f"{k}={v}")
    return "; ".join(partes)


class Historial:
    """Registro de los cambios a las series de una sesión de co-datación."""

    def __init__(self, carpeta: str | None = None, escribir: bool = True):
        self._inicio = datetime.datetime.now()
        self._carpeta = carpeta or carpeta_historial()
        self._escribir = bool(escribir)
        self._ruta = None            # se crea con el primer evento
        self._eventos: list[dict] = []
        self._originales: dict[str, dict] = {}
        self._ultima_huella: dict[str, str] = {}
        self._cache_archivos: dict[tuple, str | None] = {}
        self._fallo_escritura = False

    # ── Sesión ─────────────────────────────────────────────────────────

    def cabecera(self) -> dict:
        """Versiones y sistema: lo necesario para repetir la sesión."""
        return {
            "tipo": "sesion",
            "inicio": self._inicio.astimezone().isoformat(timespec="seconds"),
            "dpi": VERSION,
            "python": platform.python_version(),
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "sistema": f"{platform.system()} {platform.release()}",
        }

    @property
    def ruta_sesion(self) -> str | None:
        """Archivo JSON Lines de esta sesión (None si aún no hay eventos o
        no se pudo escribir)."""
        return self._ruta

    @property
    def carpeta(self) -> str:
        return self._carpeta

    def _anexar(self, registro: dict) -> None:
        """Agrega una línea al archivo de la sesión. Si no se puede escribir
        (disco lleno, sin permisos) el historial sigue en memoria y se puede
        exportar igual; se avisa una sola vez en el registro."""
        if not self._escribir or self._fallo_escritura:
            return
        try:
            if self._ruta is None:
                os.makedirs(self._carpeta, exist_ok=True)
                nombre = self._inicio.strftime("sesion_%Y-%m-%d_%H%M%S")
                ruta = os.path.join(self._carpeta, nombre + ".jsonl")
                k = 1
                while os.path.exists(ruta):
                    k += 1
                    ruta = os.path.join(self._carpeta, f"{nombre}_{k}.jsonl")
                with open(ruta, "w", encoding="utf-8") as f:
                    f.write(json.dumps(_js.a_json(self.cabecera()),
                                       ensure_ascii=False) + "\n")
                self._ruta = ruta
            with open(self._ruta, "a", encoding="utf-8") as f:
                f.write(json.dumps(_js.a_json(registro), ensure_ascii=False) + "\n")
        except OSError:
            self._fallo_escritura = True
            logger.exception("No se pudo escribir el historial de la sesión")

    # ── Registro ───────────────────────────────────────────────────────

    def _nuevo(self, serie: str, operacion: str, descripcion: str,
               origen: str, parametros: dict | None,
               antes: dict | None, despues: dict | None,
               extra: dict | None = None) -> dict:
        ev = {
            "tipo": "evento",
            "n": len(self._eventos) + 1,
            "fecha": _ahora(),
            "serie": str(serie),
            "operacion": operacion,
            "descripcion": descripcion,
            "origen": origen,
            "parametros": dict(parametros or {}),
            "antes": antes,
            "despues": despues,
        }
        if extra:
            ev.update(extra)
        self._eventos.append(ev)
        self._anexar(ev)
        if despues is not None:
            self._ultima_huella[str(serie)] = despues["huella"]
        return ev

    def _revisar_cadena(self, serie: str, antes: dict) -> None:
        """Si la serie cambió desde el último evento sin pasar por el
        historial, lo deja anotado antes del evento nuevo."""
        previa = self._ultima_huella.get(serie)
        if previa is not None and antes is not None and previa != antes["huella"]:
            self._nuevo(
                serie, "sin_registrar",
                "La serie cambió entre el evento anterior y este por un "
                "camino que no quedó registrado.",
                "historial", None, {"rango": None, "n": None, "huella": previa},
                antes)

    def registrar_carga(self, serie: str, df, ruta: str | None = None,
                        origen: str = "archivo",
                        parametros: dict | None = None) -> dict:
        """La serie entra a la sesión. Se guardan sus valores tal cual."""
        serie = str(serie)
        st = estado(df)
        p = dict(parametros or {})
        descripcion = "Cargada"
        if ruta:
            p["archivo"] = os.path.basename(ruta)
            p["ruta"] = os.path.abspath(ruta)
            p["sha256_archivo"] = self._huella_archivo(ruta)
            descripcion = f"Cargada desde {os.path.basename(ruta)}"
        elif origen != "archivo":
            descripcion = f"Cargada desde {origen}"
        original = valores(df)
        self._originales[serie] = {"fecha": _ahora(), "estado": st,
                                   "parametros": p, **original}
        # Una carga abre una cadena nueva: lo que hubiera antes con ese
        # nombre ya salió de la lista.
        self._ultima_huella.pop(serie, None)
        return self._nuevo(serie, "cargar", descripcion, origen, p, None, st,
                           extra={"original": original})

    def registrar_generada(self, serie: str, df, parametros: dict | None = None,
                           origen: str = "pestaña Cronología") -> dict:
        """Una cronología construida en DPI entra (o reemplaza) a la lista."""
        serie = str(serie)
        st = estado(df)
        original = valores(df)
        self._originales[serie] = {"fecha": _ahora(), "estado": st,
                                   "parametros": dict(parametros or {}),
                                   **original}
        self._ultima_huella.pop(serie, None)
        return self._nuevo(serie, "generar", "Cronología generada en DPI",
                           origen, parametros, None, st,
                           extra={"original": original})

    def registrar(self, serie: str, operacion: str, df_antes, df_despues, *,
                  origen: str, descripcion: str = "",
                  parametros: dict | None = None) -> dict | None:
        """Un cambio a una serie. Devuelve el evento, o None si la serie
        quedó igual (no hay nada que auditar)."""
        serie = str(serie)
        antes = estado(df_antes)
        despues = estado(df_despues)
        if antes["huella"] == despues["huella"]:
            return None
        self._revisar_cadena(serie, antes)
        if not descripcion:
            descripcion = OPERACIONES.get(operacion, operacion)
        return self._nuevo(serie, operacion, descripcion, origen,
                           parametros, antes, despues)

    def registrar_quitada(self, serie: str, df) -> dict:
        serie = str(serie)
        st = estado(df)
        self._revisar_cadena(serie, st)
        ev = self._nuevo(serie, "quitar", "Quitada de la lista de series",
                         "lista de series", None, st, None)
        self._ultima_huella.pop(serie, None)
        return ev

    def _huella_archivo(self, ruta: str) -> str | None:
        try:
            clave = (os.path.abspath(ruta), os.path.getmtime(ruta),
                     os.path.getsize(ruta))
        except OSError:
            return None
        if clave not in self._cache_archivos:
            self._cache_archivos[clave] = huella_archivo(ruta)
        return self._cache_archivos[clave]

    # ── Consulta ───────────────────────────────────────────────────────

    def eventos(self, series=None) -> list[dict]:
        if series is None:
            return list(self._eventos)
        s = {str(x) for x in series}
        return [e for e in self._eventos if e["serie"] in s]

    def series_con_cambios(self) -> list[str]:
        """Series a las que se les hizo algo más que cargarlas."""
        vistas = []
        for e in self._eventos:
            if (e["operacion"] not in ("cargar", "generar", "quitar")
                    and e["serie"] not in vistas):
                vistas.append(e["serie"])
        return vistas

    def original(self, serie: str) -> dict | None:
        return self._originales.get(str(serie))

    def filas(self, series=None) -> list[dict]:
        """Eventos listos para una tabla o un CSV.

        Los clics seguidos en − / + sobre la misma serie se juntan en una
        fila (el archivo de la sesión los guarda uno por uno).
        """
        filas: list[dict] = []
        for e in self.eventos(series):
            ult = filas[-1] if filas else None
            if (ult is not None and e["operacion"] == "mover"
                    and ult["operacion"] == "mover"
                    and ult["serie"] == e["serie"]
                    and ult["origen"] == e["origen"]):
                total = (ult["parametros"].get("años", 0)
                         + e["parametros"].get("años", 0))
                ult["parametros"] = dict(ult["parametros"], años=total,
                                         clics=ult["parametros"].get("clics", 1) + 1)
                ult["descripcion"] = f"Movida {total:+d} años"
                ult["despues"] = e["despues"]
                ult["hasta"] = e["n"]
                continue
            f = dict(e)
            f["parametros"] = dict(e.get("parametros") or {})
            filas.append(f)
        return filas

    # ── Exportación ────────────────────────────────────────────────────

    COLUMNAS_CSV = ("n", "fecha", "serie", "operación", "descripción", "origen",
                    "rango antes", "rango después", "anillos antes",
                    "anillos después", "huella antes", "huella después",
                    "parámetros")

    def exportar_csv(self, ruta: str, series=None) -> int:
        """Tabla legible (punto y coma, UTF-8 con BOM para Excel)."""
        filas = self.filas(series)
        with open(ruta, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(self.COLUMNAS_CSV)
            for e in filas:
                a = e.get("antes") or {}
                d = e.get("despues") or {}
                n = str(e["n"]) if "hasta" not in e else f"{e['n']}–{e['hasta']}"
                w.writerow([
                    n, e["fecha"], e["serie"],
                    OPERACIONES.get(e["operacion"], e["operacion"]),
                    e["descripcion"], e["origen"],
                    _texto_rango(a.get("rango")), _texto_rango(d.get("rango")),
                    a.get("n", "") if a.get("n") is not None else "",
                    d.get("n", "") if d.get("n") is not None else "",
                    a.get("huella", ""), d.get("huella", ""),
                    _texto_parametros(e.get("parametros")),
                ])
        return len(filas)

    def exportar_json(self, ruta: str, actuales: dict | None = None,
                      series=None) -> None:
        """Todo: versiones, eventos, y por serie el original y el actual.

        `actuales` es {nombre: DataFrame} con las series como están ahora.
        """
        evs = self.eventos(series)
        nombres = []
        for e in evs:
            if e["serie"] not in nombres:
                nombres.append(e["serie"])
        por_serie = {}
        for nom in nombres:
            ent = {}
            orig = self._originales.get(nom)
            if orig is not None:
                ent["original"] = orig
            if actuales is not None and nom in actuales:
                ent["actual"] = {"estado": estado(actuales[nom]),
                                 **valores(actuales[nom])}
            por_serie[nom] = ent
        datos = {
            "formato": "DPI historial de co-datación 1",
            "sesion": self.cabecera(),
            "exportado": _ahora(),
            "archivo_sesion": self._ruta,
            "eventos": [{k: v for k, v in e.items() if k != "original"}
                        for e in evs],
            "series": por_serie,
        }
        _js.guardar_json(ruta, datos)

    def para_metadatos(self, series) -> list[dict]:
        """Resumen para los metadatos de una cronología exportada: los
        cambios hechos a las series que la forman, sin los valores."""
        out = []
        for e in self.filas(series):
            if e["operacion"] in ("cargar", "quitar"):
                continue
            out.append({
                "fecha": e["fecha"], "serie": e["serie"],
                "operacion": e["operacion"], "descripcion": e["descripcion"],
                "origen": e["origen"], "parametros": e.get("parametros") or {},
                "antes": e.get("antes"), "despues": e.get("despues"),
            })
        return out


def leer_sesion(ruta: str) -> tuple[dict, list[dict]]:
    """Lee un archivo de sesión (.jsonl): devuelve (cabecera, eventos).

    Una línea cortada al final (el programa se cerró mientras escribía) se
    descarta y lo anterior se conserva.
    """
    cab, evs = {}, []
    with open(ruta, encoding="utf-8") as f:
        for linea in f:
            linea = linea.strip()
            if not linea:
                continue
            try:
                r = json.loads(linea)
            except json.JSONDecodeError:
                continue
            if r.get("tipo") == "sesion":
                cab = r
            elif r.get("tipo") == "evento":
                evs.append(r)
    return cab, evs
