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

AÑO DE INCLINACIÓN. Con dos radios se calcula, año por año, el índice
(a − b)/(a + b) entre el radio ancho (a) y otro (b); un aumento brusco marca
el año en que el árbol se inclinó. En el original de Braam et al. (1987) b es
un radio perpendicular a la inclinación, porque en el lado estrecho los
anillos suelen ser tan finos que no se pueden medir (Tumajer y Treml, 2013).
Con un radio opuesto el índice equivale al de Alestalo (1971), reescalado.
Con más radios se prueban todos los pares y se elige el de cambio más claro.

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
    """Índice (a − b)/(a + b) de dos radios, año por año.

    Es el de Braam et al. (1987) si `rb` es perpendicular a la inclinación, y
    el de Alestalo (1971) reescalado (2·a/(a + b) − 1) si es el opuesto.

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


# ---------------------------------------------------------------------------
# Año de inclinación
# ---------------------------------------------------------------------------
# Cómo se elige el par de radios. «ancho» es siempre el radio más largo: en
# coníferas es el lado de la madera de compresión (pendiente abajo) y en
# latifoliadas el de la madera de tensión (pendiente arriba), así que no hace
# falta saber hacia dónde estaba la pendiente.
MODOS_PAR = {
    "perpendicular": "El ancho y uno perpendicular (Braam, original)",
    "opuesto": "El ancho y el opuesto (variante)",
    "todos": "Todos los pares: el de cambio más claro",
}
MODO_PAR_DEFECTO = "perpendicular"
TOLERANCIA_ANGULO = 30.0      # «perpendicular» es 90 ± 30°; «opuesto», ≥ 150°
VENTANA_INCLINACION = 10      # años antes y después del cambio
N_SUSTITUTAS = 199


def angulo_entre(ra: dict, rb: dict) -> float:
    """Ángulo entre dos radios, de 0 a 180°."""
    return float(abs((ra["angulo"] - rb["angulo"] + 180) % 360 - 180))


def tipo_de_par(angulo: float) -> str:
    if abs(angulo - 90) <= TOLERANCIA_ANGULO:
        return "perpendicular"
    if angulo >= 180 - TOLERANCIA_ANGULO:
        return "opuesto"
    return "otro ángulo"


def pares_para_inclinacion(radios: list[dict], modo: str = MODO_PAR_DEFECTO):
    """Pares (i, j) con i el radio ancho del par. Lista vacía si no hay un
    par del tipo pedido."""
    n = len(radios)
    if n < 2:
        return []
    largo = [r["largo_mm"] for r in radios]
    if modo == "todos":
        return [((i, j) if largo[i] >= largo[j] else (j, i))
                for i in range(n) for j in range(i + 1, n)]
    i = int(np.argmax(largo))
    objetivo = 90.0 if modo == "perpendicular" else 180.0
    mejor, dif = None, np.inf
    for j in range(n):
        if j == i:
            continue
        d = abs(angulo_entre(radios[i], radios[j]) - objetivo)
        if d < dif:
            mejor, dif = j, d
    if mejor is None or dif > TOLERANCIA_ANGULO:
        return []
    return [(i, mejor)]


def _ar1_max_aumento(n, w, phi, sd, n_sus, rng):
    """Mayor aumento entre ventanas en series AR(1) sin quiebre."""
    phi = float(np.clip(phi, -0.95, 0.95))
    e = rng.standard_normal((n_sus, n))
    x = np.empty((n_sus, n))
    x[:, 0] = e[:, 0]
    k = np.sqrt(1 - phi * phi)
    for t in range(1, n):
        x[:, t] = phi * x[:, t - 1] + k * e[:, t]
    x *= sd
    c = np.concatenate([np.zeros((n_sus, 1)), np.cumsum(x, axis=1)], axis=1)
    t = np.arange(w, n - w + 1)
    d = (c[:, t + w] - c[:, t]) / w - (c[:, t] - c[:, t - w]) / w
    return d.max(axis=1)


def cambio_de_nivel(serie: pd.Series, ventana: int = VENTANA_INCLINACION,
                    n_sustitutas: int = N_SUSTITUTAS, semilla: int = 0) -> dict:
    """El año del mayor aumento sostenido de una serie anual.

    Para cada año t se compara la media de los `ventana` años desde t con la
    de los `ventana` años anteriores; el año es el de la diferencia más
    grande. `p` dice con qué frecuencia una serie sin quiebre, con la misma
    variabilidad y la misma persistencia de un año al siguiente (un AR(1)),
    da un aumento así de grande en algún año: tiene en cuenta que se buscó
    el máximo entre todos los años. La variabilidad y la persistencia se
    miden DESPUÉS de quitar el salto encontrado; medidas sobre la serie
    entera, el propio salto las infla y la prueba no detecta casi nada.

    Medido en pares sintéticos con el ruido de rodelas reales (la variación
    año a año del índice es 0,17 en la mediana de 23 rodelas de Austrocedrus
    de Bardas Blancas y 0,20 en las sintéticas), con el lado ancho creciendo
    un 80 % más desde un año conocido: con ventana de 10 años el año queda a
    ±3 del verdadero en 33 de 40, sea la inclinación sostenida o de 15 años, y
    sin inclinación p < 0,05 sale en 1 de 100. Con segmentos completos en vez
    de ventanas se detecta mejor un cambio sostenido, pero el año de uno
    pasajero se pierde (±3 en 8 de 40).
    """
    x = pd.to_numeric(serie, errors="coerce").dropna().sort_index()
    w = int(ventana)
    vacio = {"anio": None, "cambio": np.nan, "antes": np.nan, "despues": np.nan,
             "z": np.nan, "p": np.nan, "ventana": w, "n_anios": int(len(x))}
    n = len(x)
    if w < 2 or n < 2 * w + 1:
        return vacio
    v = x.to_numpy(dtype=float)
    c = np.concatenate([[0.0], np.cumsum(v)])
    t = np.arange(w, n - w + 1)
    antes = (c[t] - c[t - w]) / w
    despues = (c[t + w] - c[t]) / w
    d = despues - antes
    k = int(np.argmax(d))
    z = np.nan
    tk = int(t[k])
    r = v.copy()
    r[:tk] -= v[:tk].mean()
    r[tk:] -= v[tk:].mean()
    sd = float(np.std(r))
    if sd > 0:
        z = float(d[k] / (sd * np.sqrt(2.0 / w)))
    if sd > 0 and n_sustitutas:
        den = float(np.sum(r * r))
        phi = float(np.sum(r[1:] * r[:-1]) / den) if den > 0 else 0.0
        rng = np.random.default_rng(semilla)
        mx = _ar1_max_aumento(n, w, phi, sd, int(n_sustitutas), rng)
        p = float((1 + np.sum(mx >= d[k])) / (len(mx) + 1))
    else:
        p = np.nan
    return {"anio": int(x.index[t[k]]), "cambio": float(d[k]),
            "antes": float(antes[k]), "despues": float(despues[k]),
            "z": z, "p": p, "ventana": w, "n_anios": int(n)}


def inclinacion(radios: list[dict], modo: str = MODO_PAR_DEFECTO,
                ventana: int = VENTANA_INCLINACION,
                n_sustitutas: int = N_SUSTITUTAS) -> dict:
    """Año de inclinación con el índice de Braam, para los pares del modo.

    Devuelve {"modo", "pares": [...], "motivo"}; los pares van del cambio más
    claro (menor p, después mayor z) al menos claro. `motivo` explica por qué
    no hay pares cuando la lista queda vacía.
    """
    out = {"modo": modo, "pares": [], "motivo": ""}
    if len(radios) < 2:
        out["motivo"] = (f"Hace falta medir al menos dos radios; hay "
                         f"{len(radios)}.")
        return out
    pares = pares_para_inclinacion(radios, modo)
    if not pares:
        i = int(np.argmax([r["largo_mm"] for r in radios]))
        angs = ", ".join(f"{r['nombre']} a {angulo_entre(radios[i], r):.0f}°"
                         for j, r in enumerate(radios) if j != i)
        que = "perpendicular (90 ± 30°)" if modo == "perpendicular" else "opuesto (≥ 150°)"
        out["motivo"] = (f"Ningún radio queda {que} del más ancho, "
                         f"{radios[i]['nombre']}: {angs}.")
        return out
    for i, j in pares:
        par = indice_par(radios[i], radios[j])
        res = cambio_de_nivel(par["anual"], ventana, n_sustitutas,
                              semilla=1000 * i + j)
        ang = angulo_entre(radios[i], radios[j])
        out["pares"].append({"i": i, "j": j, "ancho": radios[i]["nombre"],
                             "otro": radios[j]["nombre"], "angulo": ang,
                             "tipo": tipo_de_par(ang), **res})
    out["pares"].sort(key=lambda f: (f["anio"] is None,
                                     f["p"] if np.isfinite(f["p"]) else 2.0,
                                     -(f["z"] if np.isfinite(f["z"]) else -np.inf)))
    # Elegir el mejor entre varios pares es otra forma de buscar el máximo:
    # su p se corrige multiplicándola por el número de pares (Bonferroni,
    # conservador porque los pares comparten radios).
    k = len(out["pares"])
    for f in out["pares"]:
        f["p_corregida"] = (float(min(1.0, f["p"] * k)) if k > 1 and np.isfinite(f["p"])
                            else f["p"])
    if all(f["anio"] is None for f in out["pares"]):
        out["motivo"] = (f"Los radios tienen menos de {2 * ventana + 1} años "
                         "en común: no alcanza para comparar antes y después.")
    return out


# ---------------------------------------------------------------------------
# Rodela escaneada: borde y médula desde la imagen
# ---------------------------------------------------------------------------
# En una rodela escaneada el borde se ve solo, porque el fondo del escáner es
# uniforme, y la forma no necesita radios. Eso importa en especies como la
# queñoa (Polylepis), donde no se puede medir más de uno o dos radios.

def _reducir(img, max_lado):
    import cv2
    h, w = img.shape[:2]
    f = min(1.0, float(max_lado) / max(h, w))
    if f < 1.0:
        img = cv2.resize(img, (int(round(w * f)), int(round(h * f))),
                         interpolation=cv2.INTER_AREA)
    return img, f


def _refinar_grabcut(chico: np.ndarray, c0, max_lado: int = 700):
    """Afina el contorno con GrabCut, que modela el color de la madera y del
    fondo en vez de solo medir la distancia al color del marco. Ayuda cuando
    la rodela se escaneó sobre un tablero de madera de color parecido, que la
    primera pasada incluye o confunde. Devuelve el contorno en coordenadas de
    `chico`, o None."""
    import cv2
    img, g = _reducir(chico, max_lado)
    h, w = img.shape[:2]
    mascara = np.full((h, w), cv2.GC_PR_BGD, np.uint8)
    if c0 is not None:
        poli = np.zeros((h, w), np.uint8)
        cv2.fillPoly(poli, [(np.asarray(c0) * g).astype(np.int32)], 1)
        mascara[poli > 0] = cv2.GC_PR_FGD
        k = max(3, int(0.1 * min(h, w)))
        mascara[cv2.erode(poli, np.ones((k, k), np.uint8)) > 0] = cv2.GC_FGD
    else:
        mascara[h // 4:3 * h // 4, w // 4:3 * w // 4] = cv2.GC_PR_FGD
    bgd, fgd = np.zeros((1, 65)), np.zeros((1, 65))
    try:
        cv2.grabCut(img, mascara, None, bgd, fgd, 5, cv2.GC_INIT_WITH_MASK)
    except cv2.error:
        return None
    fg = np.where((mascara == cv2.GC_FGD) | (mascara == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    fg = cv2.morphologyEx(cv2.morphologyEx(fg, cv2.MORPH_CLOSE, k, iterations=2),
                          cv2.MORPH_OPEN, k)
    cs, _ = cv2.findContours(fg, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not cs:
        return None
    return max(cs, key=cv2.contourArea).reshape(-1, 2).astype(float) / g


def detectar_contorno(img_bgr: np.ndarray, max_lado: int = 900, refinar: bool = True):
    """Contorno de la rodela, en píxeles de la imagen completa.

    El color del fondo se toma del marco de la imagen; lo que se aparta de él
    es madera. Se umbraliza esa distancia de color con Otsu, se cierran las
    grietas, se rellenan los huecos y se queda la mancha más grande, que es la
    rodela aunque haya etiquetas o reglas alrededor. Después se afina con
    GrabCut (ver `_refinar_grabcut`). Devuelve un arreglo N×2, o None si no
    encuentra algo razonable (menos del 3 % de la imagen o casi toda ella).

    Probado en 25 rodelas de Bardas Blancas escaneadas sobre tablero: sobre un
    fondo que contrasta el borde sale bien; sobre un tablero de color parecido
    o con la rodela cortada por el borde de la imagen, a veces no, y para eso
    está el modo de marcar el borde a mano.
    """
    import cv2
    chico, f = _reducir(img_bgr, max_lado)
    lab = cv2.cvtColor(chico, cv2.COLOR_BGR2LAB).astype(np.float32)
    h, w = lab.shape[:2]
    m = max(2, int(0.02 * min(h, w)))
    marco = np.concatenate([lab[:m].reshape(-1, 3), lab[-m:].reshape(-1, 3),
                            lab[:, :m].reshape(-1, 3), lab[:, -m:].reshape(-1, 3)])
    fondo = np.median(marco, axis=0)
    dist = np.sqrt(((lab - fondo) ** 2).sum(axis=2))
    dist = cv2.GaussianBlur(dist, (0, 0), 2)
    d8 = cv2.normalize(dist, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    _, mascara = cv2.threshold(d8, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    k = max(3, int(0.015 * min(h, w)) | 1)
    nucleo = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
    mascara = cv2.morphologyEx(mascara, cv2.MORPH_CLOSE, nucleo, iterations=2)
    mascara = cv2.morphologyEx(mascara, cv2.MORPH_OPEN, nucleo)
    contornos, _ = cv2.findContours(mascara, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    c = (max(contornos, key=cv2.contourArea).reshape(-1, 2).astype(float)
         if contornos else None)

    def _plausible(cc):
        if cc is None or len(cc) < 3:
            return False
        frac = cv2.contourArea(cc.astype(np.float32).reshape(-1, 1, 2)) / float(h * w)
        return 0.03 <= frac <= 0.97
    if refinar:
        c1 = _refinar_grabcut(chico, c if _plausible(c) else None)
        if _plausible(c1):
            c = c1
    if not _plausible(c):
        return None
    return c / f


def muestrear_contorno(contorno: np.ndarray, n: int = 48) -> np.ndarray:
    """n puntos repartidos a igual distancia a lo largo del contorno."""
    c = np.asarray(contorno, dtype=float)
    cerrado = np.vstack([c, c[:1]])
    seg = np.hypot(*np.diff(cerrado, axis=0).T)
    acum = np.concatenate([[0.0], np.cumsum(seg)])
    objetivo = np.linspace(0, acum[-1], n, endpoint=False)
    x = np.interp(objetivo, acum, cerrado[:, 0])
    y = np.interp(objetivo, acum, cerrado[:, 1])
    return np.column_stack([x, y])


def centroide_poligono(pts: np.ndarray) -> np.ndarray:
    x, y = pts[:, 0], pts[:, 1]
    x1, y1 = np.roll(x, -1), np.roll(y, -1)
    cruz = x * y1 - x1 * y
    a = cruz.sum() / 2.0
    if abs(a) < 1e-12:
        return pts.mean(axis=0)
    return np.array([((x + x1) * cruz).sum(), ((y + y1) * cruz).sum()]) / (6.0 * a)


def _alcance_poligono(pts: np.ndarray, origen: np.ndarray, direccion: np.ndarray) -> float:
    """Distancia desde `origen` hasta el borde del polígono en `direccion`."""
    d = direccion / np.hypot(*direccion)
    mejor = np.inf
    a = pts
    b = np.roll(pts, -1, axis=0)
    for p, q in zip(a, b):
        e = q - p
        den = d[0] * (-e[1]) - d[1] * (-e[0])
        if abs(den) < 1e-12:
            continue
        w = p - origen
        t = (w[0] * (-e[1]) - w[1] * (-e[0])) / den
        s = (d[0] * w[1] - d[1] * w[0]) / den
        if t > 0 and 0 <= s <= 1:
            mejor = min(mejor, t)
    return float(mejor)


def indices_rodela(borde: np.ndarray, medula: np.ndarray,
                   centro: np.ndarray | None = None) -> dict:
    """Forma y médula con el contorno completo de una rodela (en mm).

    La forma sale de la elipse ajustada al contorno. La médula se mide
    respecto del contorno REAL, no de la elipse: su distancia al centro de la
    rodela dividida por la distancia del centro al borde en esa misma
    dirección. En una rodela lobulada la elipse describe mal dónde está el
    borde, y eso movería la cifra sin que la médula se haya movido. El centro
    es el centroide del contorno, salvo que se dé otro.

    La médula no se detecta sola: se probó con el tensor de estructura sobre
    rodelas de ciprés escaneadas y falló en las cuatro, por las grietas y los
    límites de duramen. Se toma del inicio de los radios o la marca el usuario.
    """
    res = indices_contorno(borde, medula)
    if len(borde) >= 12:
        c = (np.asarray(centro, dtype=float) if centro is not None
             else centroide_poligono(borde))
        res["centro"] = c
        v = np.asarray(medula, dtype=float) - c
        d = float(np.hypot(*v))
        if d > 1e-9:
            alcance = _alcance_poligono(borde, c, v)
            res["medula_relativa"] = float(d / alcance) if np.isfinite(alcance) else np.nan
            res["medula_angulo"] = float(np.degrees(np.arctan2(-v[1], v[0])) % 360)
        else:
            res["medula_relativa"], res["medula_angulo"] = 0.0, np.nan
        res["medula_mm"] = d
        res["referencia_medula"] = "contorno"
        # Diámetros extremos por el centroide: una medida de forma que no
        # supone elipse.
        angs = np.radians(np.arange(0, 180, 2))
        diam = [(_alcance_poligono(borde, c, np.array([np.cos(a), np.sin(a)])) +
                 _alcance_poligono(borde, c, -np.array([np.cos(a), np.sin(a)])))
                for a in angs]
        diam = np.array([x for x in diam if np.isfinite(x)])
        if diam.size:
            res["diametro_max_mm"] = float(diam.max())
            res["diametro_min_mm"] = float(diam.min())
    return res
