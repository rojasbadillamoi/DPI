"""
MoiCedrus — DPI · Motor de análisis tipo COFECHA
================================================

Reproduce el análisis de control de calidad de cofechado de COFECHA
(Holmes 1983) sobre una colección de series de ancho de anillo.

Este módulo calcula SOLO los números; el formato de la salida de texto vive
en `modulo_cofecha_salida.py`. Se separan a propósito para poder verificar
las cifras contra archivos .OUT reales sin depender del formato.

Procedimiento, igual que COFECHA:

1. Cada serie se estandariza como COFECHA 4.04P: spline cúbico de suavizado
   de Cook & Peters (respuesta del 50% a `rigidez_spline` años), razón,
   estabilización de la varianza, modelo autorregresivo de orden elegido por
   el primer mínimo del AIC, y log opcional (ver `estandarizar_serie`).
2. Para cada serie se construye un MAESTRO que la EXCLUYE (leave-one-out),
   promediando las demás con media aritmética.
3. La serie se correlaciona con su maestro en toda su extensión (la «Corr
   with Master» de la Parte 7) y en segmentos solapados (por defecto 50
   años avanzando 25).
4. Cada segmento se marca cuando su correlación cae bajo el nivel crítico
   (bandera A) o cuando correlaciona mejor en otra posición (bandera B).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

import modulo_cofecha_nucleo as _nuc

from modulo_codatacion import (
    _spline_cook,
    _ajustar_ar_burg,
    RIGIDEZ_SPLINE_DEFECTO,
)

# Orden máximo del modelo AR. COFECHA informa órdenes de hasta 7 en las seis
# cronologías de validación; con 10 de techo el primer mínimo del AIC nunca
# lo alcanza en ellas.
ORDEN_AR_MAXIMO_COFECHA = 10


# ---------------------------------------------------------------------------
# Estadísticos descriptivos de una serie
# ---------------------------------------------------------------------------

def sensibilidad_media(valores: np.ndarray) -> float:
    """Sensibilidad media (mean sensitivity) de Douglass.

    Media de las diferencias relativas entre anillos consecutivos:
        MS = (1/(n-1)) · Σ | 2·(xₜ₊₁ − xₜ) / (xₜ₊₁ + xₜ) |
    Mide cuánta variación año a año tiene la serie; valores altos indican
    una serie sensible al clima, que es la que sirve para cofechar.
    """
    v = np.asarray(valores, dtype=float)
    v = v[np.isfinite(v)]
    if v.size < 2:
        return float("nan")
    suma = v[1:] + v[:-1]
    with np.errstate(divide="ignore", invalid="ignore"):
        d = np.abs(2.0 * (v[1:] - v[:-1]) / suma)
    d = d[np.isfinite(d)]
    return float(np.mean(d)) if d.size else float("nan")


def autocorrelacion_lag1(valores: np.ndarray) -> float:
    """Autocorrelación de primer orden."""
    v = np.asarray(valores, dtype=float)
    v = v[np.isfinite(v)]
    if v.size < 3:
        return float("nan")
    c = v - v.mean()
    if np.std(c) == 0:
        return float("nan")
    return float(np.corrcoef(c[1:], c[:-1])[0, 1])


def nivel_critico(n: int, alfa: float = 0.01) -> float:
    """Correlación mínima significativa para n años.

    COFECHA marca los segmentos cuya correlación con el maestro no alcanza
    este nivel. Se obtiene invirtiendo el estadístico t de Student:
        r_crit = t / √(t² + n − 2)
    """
    if n is None or n < 4:
        return float("nan")
    try:
        from scipy import stats
        t = stats.t.ppf(1.0 - alfa, n - 2)
    except Exception:
        t = 2.326  # aproximación normal al 99%
    return float(t / np.sqrt(t * t + n - 2))


# ---------------------------------------------------------------------------
# Estandarización de la colección
# ---------------------------------------------------------------------------

def _sp(y: np.ndarray, rigidez) -> np.ndarray:
    return np.asarray(_spline_cook(np.asarray(y, dtype=float),
                                   nyrs=float(rigidez or RIGIDEZ_SPLINE_DEFECTO),
                                   f=0.5), dtype=float)


def _curva_cofecha(w: np.ndarray, rigidez) -> np.ndarray:
    """Curva de crecimiento: spline de Cook en escala lineal, SIN piso.

    COFECHA divide por el spline tal cual, aunque baje mucho en un extremo:
    con la estabilización de varianza que sigue, un índice alto en un año no
    descompone la serie. DPI ponía un piso en el 10 % de la media (calibrado
    sin ese paso); con el piso, las 14 series de las seis cronologías cuyo
    spline baja de ahí se alejaban de la maestra que guarda COFECHA (r hasta
    0,52), y sin él coinciden (r ≥ 0,9995).

    El piso queda solo para un spline que cruza cero, donde dividir no tiene
    sentido. Pasa en 3 de 484 series, todas de menos de 60 años, y en ellas no
    se encontró la regla de COFECHA: con el piso, su serie correlaciona entre
    0,975 y 0,996 con la de COFECHA. Invirtiendo la estabilización se ve que
    COFECHA cambia la curva en varios años del final, no solo en el que cruza
    cero; ni un piso, ni un tope al índice, ni un spline más rígido lo
    reproducen. Fuera de muestra (40 719 series de 496 sitios con corridas
    de COFECHA) esas series quedan a 0,015 de su «Corr with Master», el doble
    que el resto (0,008).

    Lo que más se aparta en esa prueba es otro caso: un spline que no cruza
    cero pero baja tanto que el índice pasa de 20 en un extremo (5 series
    únicas, hasta 0,24 de diferencia). Sin piso DPI queda bajo COFECHA y con
    un tope de 10 queda sobre ella, sin un valor que sirva a todas.
    """
    s = _sp(w, rigidez)
    if not np.all(np.isfinite(s)) or np.any(s <= 0):
        pos = w[w > 0]
        media = float(np.mean(pos)) if pos.size else 1e-6
        s = np.where(np.isfinite(s), s, media)
        s = np.maximum(s, 0.10 * media)
    return s


def _estabilizar_varianza(indice: np.ndarray, rigidez) -> np.ndarray:
    """Estabilización de la varianza del índice, como COFECHA 4.04P.

    Los desvíos respecto de la media se dividen por un spline de sus valores
    absolutos (de la misma rigidez que el de crecimiento) y se vuelven a
    escalar. Es el «Stabilize variance» que el manual de la DPL describe para
    ARSTAN; en la sección de COFECHA no figura, pero está en su maestra.

    Se encontró guardando la maestra (opción 6) de un archivo con dos copias
    de la misma serie, donde la maestra ES la serie transformada antes del AR.
    Sobre las 484 series de las seis cronologías de validación
    (`Validacion/cofecha_transformacion.py`), la transformación de DPI sin
    este paso correlacionaba 0,90 (mediana) con la de COFECHA; con él, la
    maestra de COFECHA se reproduce con r > 0,99999 en el 96 % de las series
    y r > 0,9999 en el 97 %.

    La amplitud no está documentada. Ajustada serie por serie, sale 0,878
    veces la desviación típica de los desvíos, salvo que eso deje el año más
    bajo cerca de cero: entonces 0,87 de la amplitud que lo dejaría
    exactamente en cero. COFECHA 6.06P, el ejecutable suelto, usa 0,99 y 1,0
    en vez de 0,878 y 0,87; su maestra correlaciona 0,9995 con la de 4.04P.
    """
    x = np.asarray(indice, dtype=float)
    mu = float(np.mean(x))
    d = x - mu
    sd = float(np.std(d, ddof=1)) if d.size > 1 else 0.0
    if not np.isfinite(sd) or sd <= 0:
        return x.copy()
    absd = np.abs(d)
    S = _sp(absd, rigidez)
    # Guarda: en las seis cronologías este spline nunca baja del 14 % de la
    # media de |d|, así que el piso del 5 % no cambia nada medido.
    piso = 0.05 * float(np.mean(absd))
    S = np.where(np.isfinite(S), np.maximum(S, piso), piso)
    z = d / S
    g = 0.878 * sd
    zmin = float(np.min(z))
    if zmin < 0 and mu > 0:
        g = min(g, 0.87 * (-mu / zmin))
    return mu + g * z


def _orden_ar_cofecha(x: np.ndarray, max_orden: int) -> int:
    """Orden del AR: el PRIMER mínimo local del AIC, entre 1 y `max_orden`.

    Con las varianzas de innovación de Burg sobre la serie ya estabilizada,
    coincide con el orden que informa COFECHA en 483 de 484 series. El BIC
    hasta 3 sobre el índice, que DPI usaba, acertaba 375 (77,5 %): se había
    elegido sobre 36 series y sin la estabilización de varianza.
    """
    c = np.asarray(x, dtype=float) - float(np.mean(x))
    n = len(c)
    pmax = max(1, min(int(max_orden), n // 4))
    v = [float(np.dot(c, c) / n)] + [_ajustar_ar_burg(c, p)[1]
                                     for p in range(1, pmax + 1)]
    aic = [n * np.log(max(vi, 1e-300)) + 2 * k for k, vi in enumerate(v)]
    for p in range(1, pmax):
        if aic[p + 1] >= aic[p]:
            return p
    return pmax


def _residuos_ar_cofecha(x: np.ndarray, p: int) -> np.ndarray:
    """Residuos de un AR(p) de Burg, con los valores previos al inicio en la
    media (sin retropronóstico), devueltos al nivel de la serie."""
    x = np.asarray(x, dtype=float)
    m = float(np.mean(x))
    c = x - m
    phi, _ = _ajustar_ar_burg(c, p)
    r = c.copy()
    for t in range(len(c)):
        h = [c[t - j - 1] if t - j - 1 >= 0 else 0.0 for j in range(p)]
        r[t] = c[t] - float(np.dot(phi, h))
    return r - float(np.mean(r)) + m


def _transformar_cofecha(serie_mm: pd.Series, rigidez_spline,
                         aplicar_ar: bool, max_orden_ar: int):
    """Serie de anchos → índice estabilizado y, si se pide, filtrado por AR.

    Devuelve (Series sin logaritmo, orden AR). Es la serie «filtrada» que
    informa la Parte 7 y la base de `estandarizar_serie`.
    """
    s = pd.to_numeric(serie_mm, errors="coerce").dropna().astype(float)
    s = s.sort_index()
    if s.empty:
        return s, 0
    w = s.to_numpy(dtype=float)
    media = float(np.mean(w))
    if not np.isfinite(media) or media <= 0:
        return pd.Series(dtype=float), 0
    if len(w) < 4:
        return pd.Series(w / media, index=s.index), 0
    x = w / _curva_cofecha(w, rigidez_spline)
    x = _estabilizar_varianza(x, rigidez_spline)
    orden = 0
    if aplicar_ar:
        orden = _orden_ar_cofecha(x, max_orden_ar)
        x = _residuos_ar_cofecha(x, orden)
    return pd.Series(x, index=s.index), orden


def estandarizar_serie(serie_mm: pd.Series,
                        rigidez_spline: int = RIGIDEZ_SPLINE_DEFECTO,
                        aplicar_log: bool = True,
                        aplicar_ar: bool = True,
                        max_orden_ar: int = ORDEN_AR_MAXIMO_COFECHA):
    """Estandariza una serie como COFECHA y devuelve (índice, orden AR).

    Pasos: spline de Cook (quita la tendencia de crecimiento) → índice de
    razón → estabilización de la varianza → modelo autorregresivo →
    logaritmo de x + media/6.

    El orden spline → AR → logaritmo es el del manual de la DPL (Holmes
    1994); la estabilización de varianza no figura ahí y se dedujo de la
    maestra que guarda COFECHA 4.04P. Los residuos negativos del AR se llevan
    a cero antes del logaritmo, como COFECHA. Contra la Parte 7 de las corridas
    reales de las seis cronologías de validación (484 series), la correlación
    con la maestra queda a 0,010 de la de COFECHA (antes 0,037), y a 0,017 en
    las series de 50 años o menos (antes 0,060). Ver
    `Validacion/cofecha_receta.py`.
    """
    idx, orden = _transformar_cofecha(serie_mm, rigidez_spline, aplicar_ar,
                                      max_orden_ar)
    if idx.empty:
        return idx, 0
    if aplicar_log:
        media = float(idx.mean())
        c = media / 6.0 if media > 0 else 1e-3
        # Un residuo del AR puede quedar bajo cero: pasa cuando a un anillo
        # ancho le sigue uno muy angosto y el modelo esperaba un año alto.
        # COFECHA lo lleva a cero antes del logaritmo. DPI lo dejaba en
        # log(1e-10) = −23, un año que por sí solo hundía la correlación: en
        # PRL017B, 0,15 contra el 0,490 de COFECHA; con el cero, 0,489. Pasa en
        # 11 de las 484 series de validación y en el 0,9 % de 40 719 series de
        # otros 496 sitios con corridas reales de COFECHA.
        x = np.maximum(idx.to_numpy(dtype=float), 0.0)
        idx = pd.Series(np.log(x + c), index=idx.index)
    return idx, orden


def _normalizar_columnas(mat: np.ndarray) -> np.ndarray:
    """Cada columna (una serie) a media 0 y desviación 1 sobre sus años.

    Es lo que hace COFECHA antes de promediar las series en la maestra.
    Una columna constante o vacía se deja centrada, sin escalar.
    """
    m = np.array(mat, dtype=float)
    hay = np.isfinite(m)
    n = hay.sum(axis=0)
    suma = np.where(hay, m, 0.0).sum(axis=0)
    media = np.divide(suma, n, out=np.zeros(m.shape[1]), where=n > 0)
    desv = np.where(hay, m - media, 0.0)
    var = np.divide((desv ** 2).sum(axis=0), n, out=np.zeros(m.shape[1]),
                    where=n > 0)
    sd = np.sqrt(var)
    sd = np.where(sd > 0, sd, 1.0)
    return (m - media) / sd


def _biweight(mat: np.ndarray, c: float = 9.0) -> np.ndarray:
    """Media biweight robusta por filas (ignora NaN)."""
    n_años = mat.shape[0]
    out = np.full(n_años, np.nan)
    for i in range(n_años):
        fila = mat[i]
        fila = fila[np.isfinite(fila)]
        if fila.size == 0:
            continue
        if fila.size < 3:
            out[i] = float(np.mean(fila))
            continue
        m = float(np.median(fila))
        mad = float(np.median(np.abs(fila - m)))
        if mad <= 0:
            out[i] = float(np.mean(fila))
            continue
        u = (fila - m) / (c * mad)
        w = np.where(np.abs(u) < 1, (1 - u * u) ** 2, 0.0)
        if w.sum() <= 0:
            out[i] = m
        else:
            out[i] = float((w * fila).sum() / w.sum())
    return out


def construir_maestro(indices: dict[str, pd.Series],
                       excluir: str | None = None) -> pd.Series:
    """Maestro (cronología media) a partir de las series estandarizadas.

    `excluir` deja fuera una serie: es el leave-one-out de COFECHA, que evita
    que una serie se correlacione en parte consigo misma.
    """
    usar = {k: v for k, v in indices.items() if k != excluir and not v.empty}
    if not usar:
        return pd.Series(dtype=float)
    df = pd.DataFrame(usar)
    valores = _biweight(df.to_numpy(dtype=float))
    return pd.Series(valores, index=df.index).dropna()


# ---------------------------------------------------------------------------
# Correlaciones por segmento
# ---------------------------------------------------------------------------

def _r(a: np.ndarray, b: np.ndarray) -> float:
    if a.size < 3 or np.std(a) == 0 or np.std(b) == 0:
        return float("nan")
    r = float(np.corrcoef(a, b)[0, 1])
    return r if np.isfinite(r) else float("nan")


def grilla_segmentos(primer_anio: int, ultimo_anio: int,
                      largo_segmento: int = 30, avance: int = 15):
    """Grilla GLOBAL de segmentos de la colección.

    COFECHA no define los segmentos serie por serie: usa una sola grilla para
    toda la colección y después cada serie rellena las columnas que alcanza a
    cubrir. Por eso la tabla de la Parte 5 tiene encabezados de años comunes.

    El anclaje se verificó contra CLLCOF.OUT y QLHcof.out: los segmentos
    empiezan en años DIVISIBLES POR EL AVANCE (850, 875, 900… con avance 25),
    tal como dice el manual («intermediate segments will always begin on years
    evenly divisible by the lag value»). La versión anterior los anclaba al
    último año de la colección, así que la tabla no calzaba con la de COFECHA.
    """
    if primer_anio is None or ultimo_anio is None:
        return []
    largo = int(largo_segmento)
    paso = max(int(avance), 1)
    inicio = (int(primer_anio) // paso) * paso
    tramos = []
    while inicio <= int(ultimo_anio):
        tramos.append((int(inicio), int(inicio + largo - 1)))
        inicio += paso
    return tramos


def solape_minimo(largo_segmento: int, avance: int) -> int:
    """Años de solape que exige COFECHA para evaluar un segmento.

    Deducido de las salidas reales: con segmentos de 50 años y avance de 25,
    la separación entre segmentos evaluados y omitidos cae exactamente en 26
    (todos los solapes >= 26 aparecen con valor, todos los <= 25 quedan en
    blanco), en los dos archivos y sin una sola excepción. O sea, más de la
    mitad del segmento. Antes se usaba 0,6 del largo, que descartaba de más.
    """
    return max(int(avance), 1) + 1


def correlaciones_segmento(serie: pd.Series, maestro: pd.Series,
                            largo_segmento: int = 50, avance: int = 25,
                            max_desfase: int = 10, alfa: float = 0.01,
                            grilla: list | None = None):
    """Correlación de cada segmento con el maestro y su mejor desfase.

    Devuelve una lista de diccionarios, uno por segmento, con la correlación
    en la posición actual, el mejor desfase encontrado y su correlación, y la
    bandera correspondiente:
       "A" la correlación no alcanza el nivel crítico,
       "B" correlaciona mejor en otra posición que en la fechada.
    """
    if serie.empty or maestro.empty:
        return []

    ys = serie.index.to_numpy(np.int64)
    vs = serie.to_numpy(dtype=float)
    ym = maestro.index.to_numpy(np.int64)
    vm = maestro.to_numpy(dtype=float)

    ini, fin = int(ys.min()), int(ys.max())
    # Cobertura mínima para que una serie participe de un segmento.
    # Calibrado con COS3COF.OUT: COFECHA acepta un solape de 18 años en un
    # segmento de 30 (COS085B) pero descarta uno de 14 (COS140B).
    minimo = solape_minimo(largo_segmento, avance)
    if grilla is None:
        grilla = grilla_segmentos(ini, fin, largo_segmento, avance)
    segmentos = []
    # La serie solo participa de los segmentos que alcanza a cubrir. El
    # primero y el último se corren hasta el borde de la serie con el largo
    # completo, como hace COFECHA (ver `_nuc.tramos_de_serie`).
    evaluados = [(i_, f_) for i_, f_ in grilla
                 if ((ys >= i_) & (ys <= f_)).sum() >= minimo]
    largo = int(largo_segmento)
    for j_, (inicio, f_seg) in enumerate(evaluados):
        lo, hi = inicio, f_seg
        if j_ == 0:
            lo, hi = ini, min(ini + largo - 1, fin)
        if j_ == len(evaluados) - 1:
            lo, hi = max(fin - largo + 1, ini), fin
            if j_ == 0:
                lo = ini
        if segmentos and (segmentos[-1]["anio_ini"], segmentos[-1]["anio_fin"]) == (lo, hi):
            continue                 # serie de un solo segmento: COFECHA cuenta uno
        m = (ys >= lo) & (ys <= hi)
        res = {"inicio": int(inicio), "fin": int(f_seg),
               "anio_ini": int(lo), "anio_fin": int(hi)}
        rs = {}
        for sh in range(-max_desfase, max_desfase + 1):
            com, ia, ib = np.intersect1d(ys[m] + sh, ym,
                                         assume_unique=True,
                                         return_indices=True)
            if len(com) < minimo:
                continue
            val = _r(vs[m][ia], vm[ib])
            if np.isfinite(val):
                rs[sh] = (val, len(com))
        res["rs_por_desfase"] = {k: v[0] for k, v in rs.items()}
        if 0 in rs:
            r0, n0 = rs[0]
            res["r"] = r0
            res["n"] = n0
            crit = nivel_critico(n0, alfa)
            res["critico"] = crit
            mejor_sh = max(rs, key=lambda k: rs[k][0])
            res["mejor_desfase"] = int(mejor_sh)
            res["mejor_r"] = rs[mejor_sh][0]
            bandera = ""
            if mejor_sh != 0 and rs[mejor_sh][0] > r0:
                bandera = "B"
            elif np.isfinite(crit) and r0 < crit:
                bandera = "A"
            res["bandera"] = bandera
            segmentos.append(res)
    return segmentos


def aporte_por_anio(serie: pd.Series, maestro: pd.Series,
                     desde: int | None = None, hasta: int | None = None,
                     n_extremos: int = 4):
    """Cuánto sube o baja cada año la correlación con la maestra.

    Es la subsección [B] de COFECHA: se recalcula la correlación quitando un
    año a la vez; los años cuya ausencia SUBE la correlación son los que la
    estaban bajando (candidatos a error de medición o de fechado).
    Devuelve (lista_bajan, lista_suben, r_del_tramo).
    """
    com = serie.index.intersection(maestro.index)
    if desde is not None:
        com = com[(com >= desde) & (com <= hasta)]
    if len(com) < 5:
        return [], [], float("nan")
    a = serie.loc[com].to_numpy(dtype=float)
    b = maestro.loc[com].to_numpy(dtype=float)
    r_todo = _r(a, b)
    if not np.isfinite(r_todo):
        return [], [], float("nan")
    efectos = []
    for i in range(len(com)):
        m = np.ones(len(com), dtype=bool)
        m[i] = False
        r_sin = _r(a[m], b[m])
        if np.isfinite(r_sin):
            # efecto de INCLUIR ese año
            efectos.append((int(com[i]), r_todo - r_sin))
    efectos.sort(key=lambda t: t[1])
    bajan = efectos[:n_extremos]
    suben = list(reversed(efectos[-n_extremos:]))
    return bajan, suben, r_todo


def anillos_ausentes(serie_mm: pd.Series) -> list[int]:
    """Años con anillo ausente (valor cero)."""
    s = pd.to_numeric(serie_mm, errors="coerce")
    return [int(a) for a, v in s.items() if np.isfinite(v) and v == 0]


def valores_atipicos(serie_mm: pd.Series, todas: dict[str, pd.Series],
                      sd_alto: float = 3.0, sd_bajo: float = -4.5):
    """Años cuyo valor se aparta mucho de la media de ese año en la colección."""
    fuera = []
    for anio, val in pd.to_numeric(serie_mm, errors="coerce").items():
        if not np.isfinite(val):
            continue
        otros = [float(o.get(anio, np.nan)) for o in todas.values()]
        otros = [x for x in otros if np.isfinite(x)]
        if len(otros) < 4:
            continue
        m, sd = float(np.mean(otros)), float(np.std(otros))
        if sd <= 0:
            continue
        z = (float(val) - m) / sd
        if z >= sd_alto or z <= sd_bajo:
            fuera.append((int(anio), float(z)))
    return fuera


def cambios_divergentes(serie_mm: pd.Series, todas: dict[str, pd.Series],
                         umbral_sd: float = 4.0):
    """Cambios año a año muy distintos del cambio medio de las otras series.

    Es la subsección [C] de COFECHA. Para cada par de años consecutivos se
    calcula el cambio relativo de la serie y se compara con la distribución
    de ese mismo cambio en las demás series. Un cambio que se aparta muchas
    desviaciones típicas suele delatar un anillo mal medido, un falso anillo
    o un límite de anillo mal ubicado — y a diferencia de la correlación,
    señala el par de años exacto.
    """
    s = pd.to_numeric(serie_mm, errors="coerce").dropna()
    if len(s) < 3:
        return []

    def _cambio(x: pd.Series, a: int):
        """Cambio relativo entre el año a y el siguiente."""
        if a not in x.index or (a + 1) not in x.index:
            return np.nan
        v0, v1 = float(x.loc[a]), float(x.loc[a + 1])
        den = v0 + v1
        if den <= 0:
            return np.nan
        return 2.0 * (v1 - v0) / den

    fuera = []
    for a in s.index[:-1]:
        propio = _cambio(s, int(a))
        if not np.isfinite(propio):
            continue
        otros = []
        for nom, o in todas.items():
            if o is serie_mm:
                continue
            c = _cambio(pd.to_numeric(o, errors="coerce").dropna(), int(a))
            if np.isfinite(c):
                otros.append(c)
        if len(otros) < 4:
            continue
        m, sd = float(np.mean(otros)), float(np.std(otros))
        if sd <= 0:
            continue
        z = (propio - m) / sd
        if abs(z) >= umbral_sd:
            fuera.append((int(a), int(a) + 1, float(z)))
    return fuera


def _indices_segmento(anios: np.ndarray, ini_anio: int, fin_anio: int):
    """Convierte un tramo de años en posiciones [a, b) del arreglo alineado."""
    a = int(np.searchsorted(anios, ini_anio, side="left"))
    b = int(np.searchsorted(anios, fin_anio, side="right"))
    return a, b


def _pares_por_desfase(col: np.ndarray, maestro: np.ndarray,
                        max_desfase: int) -> dict:
    """Sumas acumuladas del par serie–maestro para cada desfase.

    Desplazar la serie `sh` años equivale a leer el maestro `sh` posiciones
    más adelante, porque el arreglo está alineado año a año sin huecos. Con
    las acumuladas listas, la correlación de cualquier segmento en cualquier
    desfase sale en tiempo constante.
    """
    n = col.size
    fuera = np.full(n, np.nan)
    acum = {}
    for sh in range(-max_desfase, max_desfase + 1):
        y = fuera.copy()
        if sh >= 0:
            if n - sh > 0:
                y[:n - sh] = maestro[sh:]
        else:
            y[-sh:] = maestro[:n + sh]
        acum[sh] = _nuc.AcumuladosPar(col, y)
    return acum


def _maestro_desplazado(maestro: np.ndarray, sh: int) -> np.ndarray:
    n = maestro.size
    y = np.full(n, np.nan)
    if sh >= 0:
        if n - sh > 0:
            y[:n - sh] = maestro[sh:]
    else:
        y[-sh:] = maestro[:n + sh]
    return y


def analizar_coleccion(series_mm: dict,
                        largo_segmento: int = 50, avance: int = 25,
                        rigidez_spline: int = RIGIDEZ_SPLINE_DEFECTO,
                        aplicar_log: bool = True, aplicar_ar: bool = True,
                        max_orden_ar: int = ORDEN_AR_MAXIMO_COFECHA,
                        max_desfase: int = 10,
                        alfa: float = 0.01, maestro_robusto: bool = False,
                        progreso=None, cancelado=None) -> dict:
    """Analiza una colección completa al estilo COFECHA.

    `series_mm` es {nombre: Series de anchos en mm indexada por año}.

    `progreso(fraccion, texto)` se llama de tanto en tanto para que la
    interfaz pueda mostrar avance; `cancelado()` se consulta para abortar.
    Ambos son opcionales.

    Todo el trabajo pesado ocurre sobre matrices alineadas (ver
    `modulo_cofecha_nucleo`): la versión anterior recorría las series con
    bucles de Python anidados y escalaba de forma cuadrática, hasta el punto
    de colgarse con colecciones de tamaño normal.
    """
    if not series_mm:
        raise ValueError("No hay series para analizar.")

    def _avisar(f, txt):
        if progreso is not None:
            progreso(float(f), txt)

    def _abortado():
        return bool(cancelado()) if cancelado is not None else False

    # ── 1) Estandarizar cada serie ─────────────────────────────────────
    _avisar(0.0, "Estandarizando series…")
    # DOS estandarizaciones, no una.
    #
    # Verificado guardando la serie maestra de COFECHA (opción 6) en dos
    # corridas idénticas salvo la opción 3, una con modelo autorregresivo y
    # otra sin él: los dos archivos .MAS salen IDÉNTICOS byte a byte, mientras
    # que la columna "Corr with Master" y los estadísticos filtrados sí
    # cambian entre corridas.
    #
    # O sea que COFECHA aplica el AR a la serie que pone a prueba, pero NO a
    # la maestra contra la que la compara, aunque su propia opción 3 diga
    # "Residuals are used in master dating series and testing". DPI aplicaba
    # el AR a las dos, y por eso su maestra correlacionaba 0,88 con la de
    # COFECHA en vez de 0,94.
    indices, ordenes, crudas = {}, {}, {}
    indices_maestro = {}
    filtradas = {}
    total = len(series_mm)
    for k, (nombre, s) in enumerate(series_mm.items()):
        if _abortado():
            raise InterruptedError("Análisis cancelado.")
        cruda = pd.to_numeric(s, errors="coerce").dropna().astype(float)
        if cruda.empty:
            continue
        idx, p = estandarizar_serie(
            cruda, rigidez_spline=rigidez_spline, aplicar_log=aplicar_log,
            aplicar_ar=aplicar_ar, max_orden_ar=max_orden_ar)
        if idx.empty:
            continue
        crudas[nombre] = cruda
        indices[nombre] = idx
        ordenes[nombre] = int(p)
        # Serie "filtrada" PARA INFORMAR, en escala de índice (media 1).
        # COFECHA reporta en la Parte 7 un máximo cercano a 2 y una desviación
        # cercana a 0,4, cifras propias del índice de razón; DPI las sacaba de
        # la serie logarítmica, que vive en otra escala (máximo ~1,6), así que
        # las dos últimas columnas nunca podían coincidir. Es la misma serie
        # que se pone a prueba, antes del logaritmo. Las columnas de COFECHA
        # siguen sin reproducirse exactas, pero así quedan más cerca (en las
        # 484 series de validación, el máximo a 0,24 en vez de 0,30 y la
        # desviación a 0,073 en vez de 0,096).
        try:
            idx_r, _o = _transformar_cofecha(cruda, rigidez_spline,
                                             aplicar_ar, max_orden_ar)
            filtradas[nombre] = idx_r if not idx_r.empty else idx
        except Exception:
            filtradas[nombre] = idx
        if aplicar_ar:
            idx_m, _ = estandarizar_serie(
                cruda, rigidez_spline=rigidez_spline, aplicar_log=aplicar_log,
                aplicar_ar=False, max_orden_ar=max_orden_ar)
            if not idx_m.empty:
                indices_maestro[nombre] = idx_m
        else:
            indices_maestro[nombre] = idx
        if k % 25 == 0:
            _avisar(0.35 * k / max(total, 1), "Estandarizando series…")

    if not indices:
        raise ValueError("Ninguna serie pudo estandarizarse.")

    nombres = [n for n in series_mm if n in indices]

    # ── 2) Matrices alineadas ──────────────────────────────────────────
    _avisar(0.36, "Alineando la colección…")
    M_cruda = _nuc.Matriz.desde_series({n: crudas[n] for n in nombres})
    M_idx = _nuc.Matriz.desde_series({n: indices[n] for n in nombres})
    anios_idx = M_idx.anios

    # La maestra se construye sobre la MISMA grilla de años que las series de
    # prueba, para que un desfase de k años sea k posiciones en los dos
    # arreglos.
    mas_alineado = np.full(M_idx.valores.shape, np.nan)
    for j, n in enumerate(nombres):
        sm = indices_maestro.get(n)
        if sm is None or sm.empty:
            continue
        pos = np.asarray(sm.index, dtype=np.int64) - int(anios_idx[0])
        v = sm.to_numpy(dtype=float)
        ok = (pos >= 0) & (pos < anios_idx.size) & np.isfinite(v)
        mas_alineado[pos[ok], j] = v[ok]

    # DOS maestras, y la distinción es la clave de la compatibilidad.
    #
    # `maestro_obj` (con AR) es la que se usa para CORRELACIONAR.
    # `maestro_pub` (sin AR) es la que se muestra en las Partes 3 y 4 y la que
    # equivale al archivo que COFECHA guarda con su opción 6.
    #
    # Durante mucho tiempo dedujimos que la maestra no llevaba AR, porque dos
    # corridas de COFECHA que solo diferían en la opción 3 producían archivos
    # .MAS IDÉNTICOS byte a byte, y porque esa maestra tiene autocorrelación
    # +0,40. Las dos observaciones son ciertas — pero se refieren al archivo
    # GUARDADO, no a la maestra interna.
    #
    # La prueba está en las correlaciones de la Parte 7. Sobre 274 series de
    # tres colecciones, comparando contra las corridas reales:
    #
    #     serie con AR vs maestra SIN AR   sesgo -0.0353   error 0.0410
    #     serie con AR vs maestra CON AR   sesgo +0.0043   error 0.0182
    #
    # El error cae a menos de la mitad y el sesgo sistemático desaparece. Así
    # que COFECHA guarda la maestra antes de blanquear, pero correlaciona
    # contra la blanqueada.
    #
    # Las dos promedian series NORMALIZADAS: cada una llevada a media 0 y
    # desviación 1 sobre sus propios años, para que una serie de crecimiento
    # más variable no pese más que las otras. Lo muestra la maestra que guarda
    # COFECHA de una colección entera: en CCI11 la media de las series
    # normalizadas la reproduce con r = 0,99998 y la media sin normalizar, con
    # 0,998. En la correlación con la maestra el error baja de 0,0075 a 0,0070
    # en las 484 series de validación y de 0,0077 a 0,0067 en 40 719 series
    # de otros 496 sitios con corridas reales (mejoran 439 sitios).
    maestro_obj = _nuc.Maestro(_normalizar_columnas(M_idx.valores),
                               robusto=maestro_robusto)
    maestro_pub = _nuc.Maestro(_normalizar_columnas(mas_alineado),
                               robusto=maestro_robusto)

    # ── 3) Diagnósticos de colección, de una sola vez ──────────────────
    _avisar(0.42, "Buscando valores atípicos…")
    Z_atip = _nuc.z_leave_one_out(M_cruda.valores)
    _avisar(0.48, "Buscando cambios divergentes…")
    Z_camb = _nuc.z_leave_one_out(_nuc.matriz_cambios(M_cruda.valores))

    # Grilla global de segmentos, común a toda la colección
    grilla = grilla_segmentos(int(M_cruda.anios[0]), int(M_cruda.anios[-1]),
                              largo_segmento, avance)
    minimo = solape_minimo(largo_segmento, avance)
    desfases = list(range(-max_desfase, max_desfase + 1))

    resultados = []
    for j, nombre in enumerate(nombres):
        if _abortado():
            raise InterruptedError("Análisis cancelado.")
        if j % 10 == 0:
            _avisar(0.5 + 0.45 * j / max(len(nombres), 1),
                    f"Correlacionando ({j + 1}/{len(nombres)})…")

        col = M_idx.valores[:, j]
        maestro = maestro_obj.excluyendo(j)
        acum = _pares_por_desfase(col, maestro, max_desfase)

        # Correlación de la serie completa con su maestro
        hay = np.isfinite(col)
        pos = np.flatnonzero(hay)
        a_ser, b_ser = int(pos[0]), int(pos[-1]) + 1
        r_maestro, _n_tot = acum[0].r(a_ser, b_ser)

        # ── Segmentos ───────────────────────────────────────────────
        segs = []
        # El borde de cada serie es su primer y último año contrastables; la
        # primera y la última columna se corren hasta ahí con el largo
        # completo, como COFECHA (ver `_nuc.tramos_de_serie`).
        contrastable = hay & np.isfinite(_maestro_desplazado(maestro, 0))
        for anio_ini, anio_fin, a, b in _nuc.tramos_de_serie(
                anios_idx, hay, grilla, largo_segmento, minimo,
                borde=contrastable):
            r0, n0 = acum[0].r(a, b)
            if not np.isfinite(r0):
                continue
            rs = {}
            for sh in desfases:
                rv, nv = acum[sh].r(a, b)
                if np.isfinite(rv) and nv >= minimo:
                    rs[sh] = rv
            if 0 not in rs:
                continue
            crit = nivel_critico(n0, alfa)
            mejor_sh = max(rs, key=lambda k: rs[k])
            bandera = ""
            if mejor_sh != 0 and rs[mejor_sh] > rs[0]:
                bandera = "B"
            elif np.isfinite(crit) and rs[0] < crit:
                bandera = "A"
            segs.append({
                "inicio": int(anio_ini), "fin": int(anio_fin),
                "anio_ini": int(anios_idx[a]), "anio_fin": int(anios_idx[b - 1]),
                "r": float(rs[0]), "n": int(n0), "critico": float(crit),
                "mejor_desfase": int(mejor_sh),
                "mejor_r": float(rs[mejor_sh]),
                "rs_por_desfase": rs, "bandera": bandera,
            })

        # ── [B] efecto de cada año sobre la correlación ─────────────
        y0 = _maestro_desplazado(maestro, 0)
        p_g, ef_g, r_g = _nuc.r_quitando_cada_punto(col, y0)
        b_global = _extremos(anios_idx, p_g, ef_g)
        b_segmentos = []
        for sg in segs:
            if not sg.get("bandera"):
                continue
            a, b = _indices_segmento(anios_idx, sg["anio_ini"], sg["anio_fin"])
            ps, es, rs_ = _nuc.r_quitando_cada_punto(col[a:b], y0[a:b])
            bj, sb = _extremos(anios_idx[a:b], ps, es)
            b_segmentos.append({"inicio": sg["anio_ini"], "fin": sg["anio_fin"],
                                "bajan": bj, "suben": sb, "r": rs_})

        # ── Correlación con la maestra ──────────────────────────────
        # La «Corr with Master» de la Parte 7 es la correlación de la serie
        # ENTERA con su maestra, no la media de sus segmentos.
        #
        # DPI informó la media de los segmentos desde que, sobre las 36 series
        # de cos8.rwl, ajustaba mejor (0,0386 contra 0,0519). Pero eso se
        # midió con la estandarización incompleta, sin la estabilización de
        # varianza. Con la transformación completa, sobre las 484 series de
        # las seis cronologías de validación contra sus corridas reales:
        #
        #                         err medio   sesgo    series <= 50 años
        #   media de segmentos      0,0216   +0,0085        0,0431
        #   correlación global      0,0104   -0,0019        0,0165
        #
        # y en 600 pares de series de árboles distintos, cada uno corrido en
        # COFECHA: 0,0419 contra 0,0130. Lo confirma COFECHA mismo: en esas
        # 484 series, su Parte 7 difiere en 0,019 (media) del promedio de sus
        # propios segmentos de la Parte 5, y coincide al redondeo solo en el
        # 26 %.
        rs_seg = [x["r"] for x in segs if np.isfinite(x["r"])]
        r_segmentos = float(np.mean(rs_seg)) if rs_seg else r_maestro

        # ── Estadísticos descriptivos ───────────────────────────────
        cruda = crudas[nombre]
        v_cruda = cruda.to_numpy(dtype=float)
        f_rep = filtradas.get(nombre)
        v_filt = (f_rep.to_numpy(dtype=float) if f_rep is not None
                  and not f_rep.empty else col[hay])
        jc = M_cruda.indice_nombre[nombre]
        col_cruda = M_cruda.valores[:, jc]
        anios_c = M_cruda.anios

        ausentes = [int(a) for a in anios_c[col_cruda == 0]]
        za = Z_atip[:, jc]
        sel_a = np.isfinite(za) & ((za >= 3.0) | (za <= -4.5))
        atipicos = [(int(a), float(z))
                    for a, z in zip(anios_c[sel_a], za[sel_a])]
        zc = Z_camb[:, jc]
        sel_c = np.isfinite(zc) & (np.abs(zc) >= 4.0)
        divergentes = [(int(a), int(a) + 1, float(z))
                       for a, z in zip(anios_c[:-1][sel_c], zc[sel_c])]

        resultados.append({
            "nombre": nombre,
            "primer_anio": int(cruda.index.min()),
            "ultimo_anio": int(cruda.index.max()),
            "n_anios": int(len(cruda)),
            "n_segmentos": len(segs),
            "n_banderas": sum(1 for s in segs if s.get("bandera")),
            "r_maestro": r_maestro,
            "r_global": r_maestro,
            "r_segmentos": r_segmentos,
            "media_cruda": float(np.mean(v_cruda)),
            "max_cruda": float(np.max(v_cruda)),
            "min_cruda": float(np.min(v_cruda)),
            "sd_cruda": float(np.std(v_cruda, ddof=1)) if v_cruda.size > 1 else float("nan"),
            "autocorr_cruda": autocorrelacion_lag1(v_cruda),
            "sensibilidad": sensibilidad_media(v_cruda),
            "max_filt": float(np.max(v_filt)) if v_filt.size else float("nan"),
            "sd_filt": float(np.std(v_filt, ddof=1)) if v_filt.size > 1 else float("nan"),
            "autocorr_filt": autocorrelacion_lag1(v_filt),
            "orden_ar": ordenes.get(nombre, 0),
            "segmentos": segs,
            "aporte_global": {"bajan": b_global[0], "suben": b_global[1],
                              "r": r_g},
            "aporte_segmentos": b_segmentos,
            "ausentes": ausentes,
            "atipicos": atipicos,
            "divergentes": divergentes,
        })

    _avisar(0.97, "Armando el resumen…")
    # NO se reordenan las series. COFECHA respeta el orden del archivo, y el
    # usuario cuenta con eso: al depurar una serie se la pone al principio
    # del .rwl para encontrarla siempre en la misma posición del informe.
    # Ordenar alfabéticamente rompía ese flujo de trabajo.

    # La maestra que se publica es la SIN AR, que es la que guarda COFECHA,
    # y en su escala: media 0 y desviación 1, como la Parte 3 y la opción 6.
    maestro_total = pd.Series(maestro_pub.valores, index=anios_idx).dropna()
    if maestro_total.size > 1 and float(maestro_total.std(ddof=0)) > 0:
        maestro_total = ((maestro_total - float(maestro_total.mean()))
                         / float(maestro_total.std(ddof=0)))
    prof = pd.Series(np.isfinite(mas_alineado).sum(axis=1), index=anios_idx)
    anios = [r["primer_anio"] for r in resultados] + \
            [r["ultimo_anio"] for r in resultados]
    rs_tot = [r["r_maestro"] for r in resultados if np.isfinite(r["r_maestro"])]
    sens = [r["sensibilidad"] for r in resultados
            if np.isfinite(r["sensibilidad"])]

    # Tramo con dos o más series: lo informa la portada de COFECHA
    con_dos = anios_idx[prof.to_numpy() >= 2]
    ausentes_totales = sum(len(r["ausentes"]) for r in resultados)
    total_anillos = int(sum(r["n_anios"] for r in resultados))
    # "Anillos comprobados" no es lo mismo que "anillos totales": un anillo
    # solo puede comprobarse si hay al menos otra serie que cubra ese año
    # (contra sí misma no se compara). COFECHA informa las dos cifras y antes
    # DPI repetía la misma en ambas.
    prof_arr = np.isfinite(mas_alineado).sum(axis=1)
    comprobables = int(np.isfinite(mas_alineado)[prof_arr >= 2].sum())

    _avisar(1.0, "Listo.")
    return {
        "series": resultados,
        "grilla": grilla,
        "critico_nominal": nivel_critico(largo_segmento, alfa),
        "indices": indices,
        "maestro": maestro_total,
        "profundidad": prof,
        "n_series": len(resultados),
        "primer_anio": min(anios) if anios else None,
        "ultimo_anio": max(anios) if anios else None,
        "primer_anio_dos": int(con_dos[0]) if con_dos.size else None,
        "ultimo_anio_dos": int(con_dos[-1]) if con_dos.size else None,
        "total_anillos": total_anillos,
        "total_comprobados": comprobables,
        "total_banderas": int(sum(r["n_banderas"] for r in resultados)),
        "total_ausentes": ausentes_totales,
        "intercorrelacion": float(np.mean(rs_tot)) if rs_tot else float("nan"),
        "sensibilidad_media": float(np.mean(sens)) if sens else float("nan"),
        "opciones": {
            "largo_segmento": largo_segmento,
            "avance": avance,
            "rigidez_spline": rigidez_spline,
            "aplicar_log": aplicar_log,
            "aplicar_ar": aplicar_ar,
            "max_orden_ar": max_orden_ar,
            "max_desfase": max_desfase,
            "maestro_robusto": maestro_robusto,
            "alfa": alfa,
        },
    }


def _extremos(anios: np.ndarray, posiciones: np.ndarray,
               efectos: np.ndarray, n_extremos: int = 4):
    """Los n años que más bajan y los que más suben la correlación."""
    if posiciones.size == 0:
        return [], []
    orden = np.argsort(efectos)
    bajan = [(int(anios[posiciones[i]]), float(efectos[i]))
             for i in orden[:n_extremos]]
    suben = [(int(anios[posiciones[i]]), float(efectos[i]))
             for i in orden[::-1][:n_extremos]]
    return bajan, suben
