# -*- coding: utf-8 -*-
"""Excentricidad de una rodela y de cada uno de sus anillos.

Con varios radios medidos desde la médula de una misma sección se pueden
separar dos cosas que el «índice de excentricidad» suele mezclar:

  FORMA     cuánto se aparta el contorno de un círculo. Se ajusta una elipse
            a los puntos del borde y se informa su excentricidad
            e = √(1 − (b/a)²), 0 para un círculo, y la razón entre sus ejes.
            Hacen falta al menos cinco radios, que es lo que determina una
            elipse; con menos no hay cómo distinguir una forma de otra.
  MÉDULA    dónde está la médula respecto de esa forma: la distancia de la
            médula al centro del contorno, dividida por la distancia del
            centro al borde en esa misma dirección. 0 es una médula centrada
            y 1 una médula en el borde. Con tres o cuatro radios se mide
            respecto de un círculo; con cinco o más, de la elipse.

Las dos se calculan para la rodela completa, con el borde de la corteza, y
también año por año, con el borde de cada anillo: la posición de cada límite
a lo largo de cada radio es la suma de los anchos medidos hasta ese año. Esa
serie anual muestra cuándo empezó el crecimiento a ser excéntrico, que es lo
que interesa al estudiar inclinación, madera de reacción o competencia.

Para dos radios opuestos se da además el índice clásico de la
dendrogeomorfología, (a − b)/(a + b) sobre los anchos de cada año
(Braam et al., 1987), con su versión acumulada sobre los radios.

Las posiciones se toman de los caminos medidos en la imagen (en píxeles) y
los anchos de lo medido (en mm). La médula es el extremo interno de cada
radio, así que los radios tienen que partir de ella; si sus puntos de
partida no coinciden, el resumen lo advierte.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

# Si los puntos de partida de los radios se separan más que esto, es probable
# que no partan todos de la médula y el resultado se lee con cuidado.
DISPERSION_MEDULA_MM = 2.0


def _xy(p):
    if hasattr(p, "x") and callable(p.x):
        return float(p.x()), float(p.y())
    return float(p[0]), float(p[1])


def radios_desde_caminos(caminos: dict, px_por_mm: float) -> list[dict]:
    """Ordena cada radio guardado de la médula a la corteza.

    Devuelve, por radio: nombre, médula y corteza en mm (coordenadas de la
    imagen divididas por la escala), dirección unitaria de la médula a la
    corteza, ángulo en grados, años y anchos en orden cronológico, y el radio
    acumulado año por año.
    """
    radios = []
    for nombre, c in (caminos or {}).items():
        coords = c.get("coords") or []
        datos = c.get("datos_medidos") or []
        if len(coords) < 2 or not datos:
            continue
        anios = np.array([int(d.get("anio", 0)) for d in datos])
        anchos = np.array([float(d.get("ancho_mm", 0.0)) for d in datos])
        # El extremo de la médula es el del año más antiguo. No se usa
        # `dir_idx` porque los archivos viejos no lo traen.
        desde_medula = anios[0] <= anios[-1]
        p0, p1 = _xy(coords[0]), _xy(coords[-1])
        medula, corteza = (p0, p1) if desde_medula else (p1, p0)
        orden = np.argsort(anios, kind="stable")
        anios, anchos = anios[orden], anchos[orden]
        medula = np.array(medula) / px_por_mm
        corteza = np.array(corteza) / px_por_mm
        v = corteza - medula
        largo = float(np.hypot(*v))
        if largo <= 0:
            continue
        radios.append({
            "nombre": nombre, "medula": medula, "corteza": corteza,
            "u": v / largo, "angulo": float(np.degrees(np.arctan2(-v[1], v[0])) % 360),
            "largo_mm": largo, "anios": anios, "anchos": anchos,
            "acumulado": np.cumsum(np.clip(anchos, 0, None)),
        })
    return radios


def ajustar_circulo(pts: np.ndarray):
    """Círculo por mínimos cuadrados (Kåsa): centro y radio."""
    x, y = pts[:, 0], pts[:, 1]
    A = np.column_stack([x, y, np.ones_like(x)])
    b = x ** 2 + y ** 2
    (c0, c1, c2), *_ = np.linalg.lstsq(A, b, rcond=None)
    cx, cy = c0 / 2, c1 / 2
    return cx, cy, float(np.sqrt(max(c2 + cx ** 2 + cy ** 2, 0.0)))


def ajustar_elipse(pts: np.ndarray):
    """Elipse por mínimos cuadrados (Fitzgibbon et al., 1999).

    Devuelve (cx, cy, a, b, ángulo del eje mayor en radianes) con a ≥ b, o
    None si los puntos no determinan una elipse. El ajuste directo garantiza
    una elipse —no una hipérbola— aun con pocos puntos.
    """
    x, y = pts[:, 0].astype(float), pts[:, 1].astype(float)
    mx, my = x.mean(), y.mean()
    s = max(np.std(x), np.std(y), 1e-12)
    x, y = (x - mx) / s, (y - my) / s
    D1 = np.column_stack([x * x, x * y, y * y])
    D2 = np.column_stack([x, y, np.ones_like(x)])
    S1, S2, S3 = D1.T @ D1, D1.T @ D2, D2.T @ D2
    try:
        T = -np.linalg.solve(S3, S2.T)
    except np.linalg.LinAlgError:
        return None
    M = S1 + S2 @ T
    M = np.array([M[2] / 2, -M[1], M[0] / 2])
    w, v = np.linalg.eig(M)
    v = np.real(v)
    cond = 4 * v[0] * v[2] - v[1] ** 2
    ok = np.where(cond > 0)[0]
    if ok.size == 0:
        return None
    a1 = v[:, ok[0]]
    A, B, C = a1
    Dd, E, F = T @ a1
    den = B * B - 4 * A * C
    if den >= 0:
        return None
    cx = (2 * C * Dd - B * E) / den
    cy = (2 * A * E - B * Dd) / den
    # Semiejes: a² y b² = 2·(AE² + CD² − BDE + (B² − 4AC)F)·((A + C) ± R) / (B² − 4AC)²
    num = 2 * (A * E * E + C * Dd * Dd - B * Dd * E + den * F)
    raiz = np.sqrt((A - C) ** 2 + B * B)
    ejes = []
    for signo in (+1, -1):
        val = num * ((A + C) + signo * raiz) / den ** 2
        if val <= 0:
            return None
        ejes.append(np.sqrt(val))
    a_ax, b_ax = max(ejes), min(ejes)
    # Dirección del eje mayor: de las dos direcciones principales de la
    # cónica, la que llega más lejos desde el centro. Se evalúa la cónica en
    # vez de fiarse de una convención de signos para el ángulo.
    theta = 0.5 * np.arctan2(B, A - C)

    def _alcance(ang):
        ux, uy = np.cos(ang), np.sin(ang)
        q = A * ux * ux + B * ux * uy + C * uy * uy
        val0 = A * cx * cx + B * cx * cy + C * cy * cy + Dd * cx + E * cy + F
        return np.sqrt(-val0 / q) if q != 0 and -val0 / q > 0 else 0.0
    if _alcance(theta + np.pi / 2) > _alcance(theta):
        theta += np.pi / 2
    return (cx * s + mx, cy * s + my, a_ax * s, b_ax * s, float(theta % np.pi))


def _radio_elipse_hacia(cx, cy, a, b, theta, punto):
    """Distancia del centro al borde de la elipse en la dirección del punto."""
    dx, dy = punto[0] - cx, punto[1] - cy
    phi = np.arctan2(dy, dx) - theta
    return a * b / np.sqrt((b * np.cos(phi)) ** 2 + (a * np.sin(phi)) ** 2)


def indices_contorno(borde: np.ndarray, medula: np.ndarray) -> dict:
    """Forma del contorno y posición de la médula respecto de él.

    `borde` son los puntos del contorno (uno por radio) y `medula` el punto
    de la médula, todo en mm.
    """
    n = len(borde)
    res = {"n_puntos": n, "forma": None, "excentricidad": np.nan,
           "razon_ejes": np.nan, "eje_mayor_mm": np.nan, "eje_menor_mm": np.nan,
           "medula_mm": np.nan, "medula_relativa": np.nan, "medula_angulo": np.nan}
    if n < 3:
        return res
    elipse = ajustar_elipse(borde) if n >= 5 else None
    if elipse is not None:
        cx, cy, a, b, th = elipse
        res.update(forma="elipse", excentricidad=float(np.sqrt(max(0.0, 1 - (b / a) ** 2))),
                   razon_ejes=float(b / a), eje_mayor_mm=float(2 * a),
                   eje_menor_mm=float(2 * b))
        r_borde = _radio_elipse_hacia(cx, cy, a, b, th, medula)
    else:
        cx, cy, r = ajustar_circulo(borde)
        res["forma"] = "círculo (pocos radios para una elipse)"
        r_borde = r
    d = float(np.hypot(medula[0] - cx, medula[1] - cy))
    res["medula_mm"] = d
    res["medula_relativa"] = float(d / r_borde) if r_borde > 0 else np.nan
    res["medula_angulo"] = float(np.degrees(np.arctan2(-(medula[1] - cy), medula[0] - cx)) % 360)
    return res


def analizar(caminos: dict, px_por_mm: float) -> dict:
    """Todo junto: la rodela completa, la serie anual y la dispersión de la
    médula. Necesita al menos dos radios."""
    radios = radios_desde_caminos(caminos, px_por_mm)
    out = {"radios": radios, "n_radios": len(radios)}
    if len(radios) < 2:
        return out
    medulas = np.array([r["medula"] for r in radios])
    medula = medulas.mean(axis=0)
    out["medula"] = medula
    out["dispersion_medula_mm"] = float(np.max(np.hypot(*(medulas - medula).T)))

    # Rodela completa: el borde es el extremo de cada radio. Se usa la
    # dirección y el largo medidos sobre la imagen, que es la geometría real.
    borde = np.array([medula + r["u"] * r["largo_mm"] for r in radios])
    out["rodela"] = indices_contorno(borde, medula)

    # Año por año: los años que tienen todos los radios.
    comunes = set(radios[0]["anios"].tolist())
    for r in radios[1:]:
        comunes &= set(r["anios"].tolist())
    filas = []
    for t in sorted(comunes):
        pts = []
        for r in radios:
            i = int(np.searchsorted(r["anios"], t))
            pts.append(medula + r["u"] * r["acumulado"][i])
        res = indices_contorno(np.array(pts), medula)
        filas.append({"anio": int(t), "excentricidad": res["excentricidad"],
                      "razon_ejes": res["razon_ejes"],
                      "medula_relativa": res["medula_relativa"]})
    out["serie"] = pd.DataFrame(filas).set_index("anio") if filas else pd.DataFrame()
    return out


def radios_opuestos(radios: list[dict]):
    """El par de radios más cercano a estar enfrentado (180°)."""
    mejor, dif = None, -1.0
    for i in range(len(radios)):
        for j in range(i + 1, len(radios)):
            d = abs((radios[i]["angulo"] - radios[j]["angulo"] + 180) % 360 - 180)
            if d > dif:
                mejor, dif = (i, j), d
    return mejor, dif


def indice_par(ra: dict, rb: dict) -> pd.DataFrame:
    """Índice (a − b)/(a + b) de dos radios, año por año (Braam et al. 1987).

    `anual` usa los anchos de cada año: dice en qué años un lado creció más
    que el otro. `acumulado` usa los radios hasta ese año: dice cuánto se ha
    corrido la médula hacia un lado hasta entonces.
    """
    sa = pd.Series(ra["anchos"], index=ra["anios"])
    sb = pd.Series(rb["anchos"], index=rb["anios"])
    ca = pd.Series(ra["acumulado"], index=ra["anios"])
    cb = pd.Series(rb["acumulado"], index=rb["anios"])
    comunes = sa.index.intersection(sb.index)
    if comunes.empty:
        return pd.DataFrame(columns=["anual", "acumulado"])
    a, b = sa.loc[comunes], sb.loc[comunes]
    suma = (a + b).replace(0, np.nan)
    sum_c = (ca.loc[comunes] + cb.loc[comunes]).replace(0, np.nan)
    return pd.DataFrame({
        "anual": (a - b) / suma,
        "acumulado": (ca.loc[comunes] - cb.loc[comunes]) / sum_c,
    })
