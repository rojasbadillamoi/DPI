"""
modulo_entrenamiento.py — Aprender a reconocer los límites de anillo de una
especie a partir de radios ya medidos.

La autodetección de siempre busca el punto más oscuro de cada banda en un
canal fijo. Eso falla de dos maneras que se repiten en las imágenes reales:

  · el límite que marca quien mide no está en el punto más oscuro sino en el
    salto de la madera tardía oscura a la temprana clara, uno o dos píxeles
    más allá; y en las rodelas de anillos angostos es una línea fina, no un
    valle ancho;
  · el canal que mejor separa los anillos cambia con la especie: en lenga y
    araucaria es el gris o el azul, en otras el b* (azul–amarillo) muestra el
    límite con el doble de contraste y el azul casi no lo ve.

Acá DPI aprende eso de las mediciones del usuario. Recorre los radios ya
medidos con una franja del ancho que se elija, lee la franja en varios
filtros y, para cada filtro, promedia cómo se ve la madera alrededor de cada
límite marcado: esa es la «firma» del límite en esa especie. Después la
busca en el resto de la franja, como haría la autodetección en una imagen
nueva, y cuenta cuántos de los límites marcados encuentra y cuántos inventa.
Se queda con el filtro (o la pareja de filtros) que mejor los encuentra.

Para que el puntaje no se engañe a sí mismo, la firma que se prueba en una
imagen se aprende con las OTRAS imágenes (validación cruzada dejando una
fuera). Con una sola imagen se deja fuera un radio; con un solo radio, un
trozo del radio.

Este módulo no usa Qt: lo usan el diálogo de entrenamiento y la
autodetección, y se puede probar solo.
"""

from __future__ import annotations

import json
import math
import os
import re
from datetime import date

import cv2
import numpy as np
from scipy.signal import find_peaks

# Filtros que se prueban: (clave, nombre para mostrar).
CANALES = [
    ("gris", "Gris"),
    ("rojo", "Rojo"),
    ("verde", "Verde"),
    ("azul", "Azul"),
    ("L", "L* · luminosidad"),
    ("a", "a* · verde–rojo"),
    ("b", "b* · azul–amarillo"),
    ("sat", "Saturación"),
    ("valor", "Brillo máximo (V)"),
]
NOMBRE_CANAL = dict(CANALES)
NOMBRE_CANAL.update({"red": "Rojo", "green": "Verde", "blue": "Azul"})


def nombre_filtro(canales) -> str:
    """«b* · azul–amarillo» o «Gris + b*» para una combinación."""
    if isinstance(canales, str):
        canales = [canales]
    if len(canales) == 1:
        return NOMBRE_CANAL.get(canales[0], canales[0])
    return " + ".join(NOMBRE_CANAL.get(c, c).split(" · ")[0] for c in canales)


# =============================================================================
# Radios medidos → tramos continuos con sus límites
# =============================================================================

def _es_limite(val) -> bool:
    """El segmento que llega a este punto cierra un anillo (False) o es un
    salto (True): el punto es el mismo límite visto en otro lugar."""
    return val is False or val is True


def tramos_de_radio(coords, es_salto, dir_idx: int = 0):
    """Parte un radio en tramos que siguen la madera sin interrupción.

    Un salto (`True`) lleva a otro lugar de la imagen y una grieta
    (`"espacio"`) cruza algo que no es madera: el perfil a lo largo de esos
    segmentos no dice nada de los anillos, así que el radio se corta ahí.
    Los puntos de inicio de grieta y los límites EW/LW no son límites de
    anillo y quedan como vértices sin marca.

    Devuelve una lista de (vertices (N, 2), es_limite (N,) bool), orientados
    de la médula a la corteza.
    """
    c = [(float(p[0]), float(p[1])) for p in coords]
    n = len(c)
    if n < 2:
        return []
    s = list(es_salto)[:n] + [False] * max(0, n - len(es_salto))
    lim = [False] + [_es_limite(s[i]) for i in range(1, n)]
    cortes = [i for i in range(1, n) if s[i] is True or s[i] == "espacio"]
    res, ini = [], 0
    for k in cortes + [n]:
        if k - ini >= 2:
            res.append((np.array(c[ini:k]), np.array(lim[ini:k], dtype=bool)))
        ini = k
    if dir_idx == 1:   # medido de la corteza a la médula
        res = [(v[::-1].copy(), l[::-1].copy()) for v, l in res[::-1]]
    return res


def sentido_de_camino(camino: dict, defecto: int = 0) -> int:
    """El sentido (dir_idx) de un radio guardado: 0 médula→corteza, 1 al revés.

    Los radios guardados antes de la 2.3.0 no traen dir_idx. Leerlos como
    médula→corteza invertía los medidos desde la corteza (todas las series
    traídas de CooRecorder): la firma quedaba al revés y el límite se buscaba
    corrido. Los años de `datos_medidos`, que van en el orden de los puntos,
    dicen el sentido; si no hay años, `defecto` (el sentido que DPI muestra
    al abrir la imagen).
    """
    d = camino.get("dir_idx")
    if d is not None:
        try:
            return 1 if int(d) == 1 else 0
        except (TypeError, ValueError):
            pass
    anios = []
    for m in camino.get("datos_medidos") or []:
        a = m.get("anio") if isinstance(m, dict) else None
        if isinstance(a, (int, float)) and a:
            anios.append(a)
    if len(anios) >= 2 and anios[0] != anios[-1]:
        return 1 if anios[0] > anios[-1] else 0
    return 1 if defecto == 1 else 0


def radios_de_json(ruta_json: str):
    """Radios de una imagen según su archivo oculto de DPI.

    Devuelve (radios, pixeles_por_mm). Cada radio es un dict con nombre,
    coords, es_salto y dir_idx. Incluye el radio en curso si tiene al menos
    tres puntos.
    """
    with open(ruta_json, "r", encoding="utf-8") as f:
        datos = json.load(f)
    act = datos.get("camino_activo") or {}
    dir_act = sentido_de_camino(act)
    radios = []
    for nombre, c in (datos.get("caminos_guardados") or {}).items():
        radios.append(dict(nombre=nombre, coords=c.get("coords", []),
                           es_salto=c.get("es_salto", []),
                           dir_idx=sentido_de_camino(c, dir_act)))
    if len(act.get("coordenadas", [])) >= 3:
        radios.append(dict(nombre="(radio en curso)", coords=act["coordenadas"],
                           es_salto=act.get("es_salto", []), dir_idx=dir_act))
    return radios, float(datos.get("pixeles_por_mm") or 0.0)


# ── Mediciones de CooRecorder (.pos) ──────────────────────────────────────

EXT_IMAGEN = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp")

# Marca que DPI escribe desde la 2.8.0 en los .pos que exporta: los puntos van
# de la corteza a la médula, como en CooRecorder.
MARCA_POS_DPI = "#C DPI: puntos de la corteza a la medula"
# Primera línea de los .pos que exportaba DPI hasta la 2.7: los puntos iban en
# el orden en que se midieron y DPI los volvía a leer de la médula a la corteza.
_CABECERA_POS_DPI_VIEJA = "formato de coordenadas compatible CooRecorder"


def parsear_pos(ruta: str, dpi_defecto: float = 2400.0) -> dict:
    """Lee un .pos de CooRecorder.

    Devuelve un dict con dpi, anio (#C DATED o None), coords (px), saltos,
    medula (px o None), imagen (nombre de #Imagefile o None) y dir_idx.
    Las coordenadas vienen en mm; dos puntos en un mismo renglón son un salto
    (el segundo es el mismo límite visto en otro lugar), como lo escribe
    CooRecorder.

    dir_idx es el sentido de los puntos (0 médula→corteza, 1 al revés).
    CooRecorder los guarda de la corteza hacia la médula; si el archivo trae
    la médula (CooRecorder 7.8 o más nuevo), el sentido sale de ella. Los .pos
    que exportaba DPI hasta la 2.7 dejaban los puntos como se midieron y DPI
    los leía de la médula a la corteza: se siguen leyendo igual.
    """
    dpi, anio, imagen, medula_mm = float(dpi_defecto), None, None, None
    mm: list[tuple[float, float]] = []
    saltos: list[bool] = []
    dpi_viejo = marca_dpi = False
    with open(ruta, "r", encoding="utf-8", errors="replace") as f:
        for linea in f:
            ln = linea.strip()
            if not ln:
                continue
            if ln.startswith("#DPI"):
                try:
                    dpi = float(ln.split()[1].replace(",", "."))
                except (IndexError, ValueError):
                    pass
            elif ln.startswith("#C DATED"):
                try:
                    anio = int(ln.split()[2])
                except (IndexError, ValueError):
                    pass
            elif ln.startswith("#Imagefile"):
                imagen = ln[len("#Imagefile"):].strip() or None
            elif ln.startswith("#C PithCoordinates"):
                m = re.search(r"(-?[\d.]+)\s*,\s*(-?[\d.]+)", ln.split("=", 1)[-1])
                if m:
                    medula_mm = (float(m.group(1)), float(m.group(2)))
            elif ln.startswith("#") or ln.startswith("SCALE") or ln.startswith("DATED"):
                if _CABECERA_POS_DPI_VIEJA in ln:
                    dpi_viejo = True
                elif ln.startswith(MARCA_POS_DPI):
                    marca_dpi = True
                continue
            else:
                for i, token in enumerate(ln.split()):
                    t = re.sub(r"[^\d.,-]", "", token)
                    if "," not in t:
                        continue
                    try:
                        x, y = map(float, t.split(",", 1))
                    except ValueError:
                        continue
                    mm.append((x, y))
                    saltos.append(False if not saltos else i > 0)
    k = dpi / 25.4 if dpi > 0 else 1.0
    coords = [(x * k, y * k) for x, y in mm]
    medula = (medula_mm[0] * k, medula_mm[1] * k) if medula_mm else None
    if medula is not None and len(coords) >= 2:
        dir_idx = 0 if math.dist(coords[0], medula) < math.dist(coords[-1], medula) else 1
    elif dpi_viejo and not marca_dpi:
        dir_idx = 0
    else:
        dir_idx = 1
    return dict(dpi=dpi, anio=anio, coords=coords, saltos=saltos,
                medula=medula, imagen=imagen, dir_idx=dir_idx)


def radios_de_pos(ruta_pos: str):
    """El radio de un .pos de CooRecorder, como `radios_de_json`:
    ([radio], pixeles_por_mm)."""
    d = parsear_pos(ruta_pos)
    nombre = os.path.splitext(os.path.basename(ruta_pos))[0]
    radio = dict(nombre=f"{nombre} (CooRecorder)", coords=d["coords"],
                 es_salto=d["saltos"], dir_idx=d["dir_idx"])
    return ([radio] if len(d["coords"]) >= 2 else []), d["dpi"] / 25.4


def _imagen_nombrada(ruta_pos: str) -> str | None:
    """El nombre de archivo de #Imagefile, leyendo solo la cabecera."""
    try:
        with open(ruta_pos, "r", encoding="utf-8", errors="replace") as f:
            for _ in range(60):
                ln = f.readline()
                if not ln:
                    break
                ln = ln.strip()
                if ln.startswith("#Imagefile"):
                    n = ln[len("#Imagefile"):].strip()
                    return n.replace("\\", "/").split("/")[-1] or None
                if ln and not ln.startswith("#") and not ln.startswith("SCALE"):
                    break
    except OSError:
        pass
    return None


def _indice_pos(carpeta: str) -> dict:
    """{ruta de imagen: [rutas .pos]} de una carpeta. Un .pos es de la imagen
    que nombra su #Imagefile, si está en la carpeta, o de la de igual nombre.
    Una rodela suele tener un .pos por radio (BBL101a.pos, BBL101b.pos), todos
    de la misma imagen."""
    try:
        nombres = sorted(os.listdir(carpeta))
    except OSError:
        return {}
    presentes = set(nombres)
    por_base = {}
    for n in nombres:
        b, e = os.path.splitext(n)
        if e.lower() in EXT_IMAGEN:
            por_base.setdefault(b, n)
    indice: dict[str, list[str]] = {}
    for n in nombres[:5000]:
        if not n.lower().endswith(".pos"):
            continue
        p = os.path.join(carpeta, n)
        img = _imagen_nombrada(p)
        if not (img and img in presentes):
            img = por_base.get(os.path.splitext(n)[0])
        if img:
            indice.setdefault(os.path.join(carpeta, img), []).append(p)
    return indice


def pos_de_imagen(ruta_imagen: str) -> list[str]:
    """Los .pos de CooRecorder de una imagen (puede tener uno por radio)."""
    ruta = os.path.abspath(ruta_imagen)
    return _indice_pos(os.path.dirname(ruta)).get(ruta, [])


def imagenes_con_pos(carpeta: str) -> list[str]:
    return sorted(_indice_pos(os.path.abspath(carpeta)))


def imagen_de_pos(ruta_pos: str) -> str | None:
    """La imagen de un .pos: la que nombra #Imagefile, si está en la misma
    carpeta, o la de igual nombre."""
    ruta = os.path.abspath(ruta_pos)
    for img, ps in _indice_pos(os.path.dirname(ruta)).items():
        if ruta in ps:
            return img
    return None


def medidas_de_imagen(ruta_imagen: str):
    """Radios medidos de una imagen: los de DPI y, si no tiene, los de los
    .pos de CooRecorder que la nombran (uno por radio).

    Devuelve (radios, pixeles_por_mm, fuente) con fuente "DPI" o
    "CooRecorder", o None si no hay radios con límites.
    """
    rj = ruta_json_de_imagen(ruta_imagen)
    if os.path.exists(rj):
        try:
            radios, ppm = radios_de_json(rj)
        except (OSError, ValueError, TypeError, AttributeError):
            radios = []
        if any(contar_limites(r) for r in radios):
            return radios, ppm, "DPI"
    radios, ppm = [], 0.0
    for rp in pos_de_imagen(ruta_imagen):
        try:
            rs, p = radios_de_pos(rp)
        except (OSError, ValueError):
            continue
        rs = [r for r in rs if contar_limites(r)]
        if not rs:
            continue
        if not ppm:
            ppm = p
        elif abs(p - ppm) > 0.01 * ppm:
            continue    # otro DPI: sus coordenadas no calzan con las de los demás
        radios += rs
    if radios:
        return radios, ppm, "CooRecorder"
    return None


def leer_imagen(ruta: str):
    """Como cv2.imread pero con tildes y eñes en la ruta (en Windows imread
    no las abre). None si no se puede leer."""
    try:
        datos = np.fromfile(ruta, dtype=np.uint8)
    except OSError:
        return None
    if datos.size == 0:
        return None
    return cv2.imdecode(datos, cv2.IMREAD_COLOR)


def ruta_json_de_imagen(ruta_imagen: str) -> str:
    d, n = os.path.split(ruta_imagen)
    return os.path.join(d, f".{n}_dpi.json")


def contar_limites(radio) -> int:
    return int(sum(l.sum() for _, l in tramos_de_radio(
        radio["coords"], radio["es_salto"], radio.get("dir_idx", 0))))


# =============================================================================
# Muestreo de la franja y filtros
# =============================================================================

def _muestrear(img_bgr: np.ndarray, vert: np.ndarray, banda: int):
    """BGR a lo largo de la poligonal: una muestra por píxel de largo y
    2·banda+1 desplazamientos perpendiculares, con interpolación bilineal.
    Devuelve (muestras (N, 2b+1, 3) float32, largo acumulado en cada vértice).
    """
    seg = np.diff(vert, axis=0)
    largo = np.hypot(seg[:, 0], seg[:, 1])
    acum = np.concatenate([[0.0], np.cumsum(largo)])
    s = np.arange(0.0, math.floor(acum[-1]) + 1.0)
    k = np.clip(np.searchsorted(acum, s, side="right") - 1, 0, len(seg) - 1)
    u = np.zeros_like(seg, dtype=float)
    ok = largo > 1e-9
    u[ok] = seg[ok] / largo[ok, None]
    px = vert[k, 0] + (s - acum[k]) * u[k, 0]
    py = vert[k, 1] + (s - acum[k]) * u[k, 1]
    nx, ny = -u[k, 1], u[k, 0]
    off = np.arange(-banda, banda + 1, dtype=float)
    mx = (px[:, None] + off[None, :] * nx[:, None]).astype(np.float32)
    my = (py[:, None] + off[None, :] * ny[:, None]).astype(np.float32)
    out = np.empty(mx.shape + (3,), np.float32)
    # cv2.remap no acepta imágenes ni mapas de 32767 px o más por lado (hay
    # tarugos escaneados de 33 000 px de alto): se muestrea por trozos de la
    # poligonal, cada uno con el recorte de la imagen que lo cubre.
    alto, ancho = img_bgr.shape[:2]
    trozo = 16000
    for a in range(0, len(s), trozo):
        bx, by = mx[a:a + trozo], my[a:a + trozo]
        x0 = min(max(0, int(math.floor(float(bx.min()))) - 2), ancho - 1)
        y0 = min(max(0, int(math.floor(float(by.min()))) - 2), alto - 1)
        x1 = max(min(ancho, int(math.ceil(float(bx.max()))) + 3), x0 + 1)
        y1 = max(min(alto, int(math.ceil(float(by.max()))) + 3), y0 + 1)
        out[a:a + trozo] = cv2.remap(
            img_bgr[y0:y1, x0:x1], bx - np.float32(x0), by - np.float32(y0),
            cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return out, acum


def _filtros(m: np.ndarray, canales=None) -> dict:
    """Muestras BGR (…, 3) en 0–255 → un arreglo por filtro, en escala 0–255."""
    canales = canales or [c for c, _ in CANALES]
    b, g, r = m[..., 0], m[..., 1], m[..., 2]
    out = {}
    lab = hsv = None
    for c in canales:
        if c == "gris":
            out[c] = 0.299 * r + 0.587 * g + 0.114 * b
        elif c in ("rojo", "red"):
            out[c] = r
        elif c in ("verde", "green"):
            out[c] = g
        elif c in ("azul", "blue"):
            out[c] = b
        elif c in ("L", "a", "b"):
            if lab is None:
                lab = cv2.cvtColor((m / 255.0).astype(np.float32), cv2.COLOR_BGR2Lab)
            out[c] = {"L": lab[..., 0] * 2.55, "a": lab[..., 1] + 128.0,
                      "b": lab[..., 2] + 128.0}[c]
        elif c in ("sat", "valor"):
            if hsv is None:
                hsv = cv2.cvtColor((m / 255.0).astype(np.float32), cv2.COLOR_BGR2HSV)
            out[c] = hsv[..., 1] * 255.0 if c == "sat" else hsv[..., 2] * 255.0
    return out


def perfiles_poligonal(img_bgr, vert, banda, canales=None):
    """Perfil de cada filtro a lo largo de la poligonal: el promedio de la
    franja a lo ancho. Devuelve (dict filtro → (N,), largo acumulado)."""
    m, acum = _muestrear(img_bgr, np.asarray(vert, float), int(banda))
    return {k: v.mean(axis=1) for k, v in _filtros(m, canales).items()}, acum


# =============================================================================
# Firma del límite y parecido
# =============================================================================

def correlacion(p: np.ndarray, firma: np.ndarray):
    """Parecido (correlación de Pearson, de −1 a 1) entre la firma y el perfil
    alrededor de cada muestra, y la desviación estándar local del perfil.

    La firma tiene largo impar, media 0 y norma 1. En los bordes, donde la
    ventana no cabe, queda NaN.
    """
    n, m = len(p), len(firma)
    h = m // 2
    par = np.full(n, np.nan)
    sd = np.full(n, np.nan)
    if n < m:
        return par, sd
    p = np.asarray(p, float)
    num = np.correlate(p, firma, mode="valid")
    c1 = np.concatenate([[0.0], np.cumsum(p)])
    c2 = np.concatenate([[0.0], np.cumsum(p * p)])
    s1 = c1[m:] - c1[:-m]
    s2 = c2[m:] - c2[:-m]
    var = np.maximum(s2 - s1 * s1 / m, 1e-9)
    par[h:n - h] = num / np.sqrt(var)
    sd[h:n - h] = np.sqrt(var / m)
    return par, sd


def _ventanas(p, limites, h):
    """Ventanas normalizadas (media 0, desviación 1) centradas en cada límite,
    como matriz (límites × 2h+1)."""
    p = np.asarray(p, float)
    i = np.round(np.asarray(limites, float)).astype(int)
    i = i[(i - h >= 0) & (i + h + 1 <= len(p))]
    if len(i) == 0:
        return np.zeros((0, 2 * h + 1))
    w = p[i[:, None] + np.arange(-h, h + 1)[None, :]]
    mu = w.mean(axis=1, keepdims=True)
    sd = w.std(axis=1, keepdims=True)
    ok = sd[:, 0] > 1e-6
    return (w[ok] - mu[ok]) / sd[ok]


def _sd_en_limites(p, limites, h):
    """Desviación local del perfil (ventana de 2h+1) en cada límite. No
    depende de la firma; es la misma que da `correlacion` en esos puntos."""
    p = np.asarray(p, float)
    m = 2 * h + 1
    i = np.round(np.asarray(limites, float)).astype(int)
    i = i[(i >= h) & (i < len(p) - h)]
    if len(i) == 0:
        return np.array([])
    c1 = np.concatenate([[0.0], np.cumsum(p)])
    c2 = np.concatenate([[0.0], np.cumsum(p * p)])
    s1 = c1[i + h + 1] - c1[i - h]
    s2 = c2[i + h + 1] - c2[i - h]
    return np.sqrt(np.maximum(s2 - s1 * s1 / m, 1e-9) / m)


def _firma_de(suma, n, sds):
    """Firma y contraste a partir de la suma de las ventanas normalizadas, su
    número y las desviaciones locales en los límites."""
    if n < 3:
        return None
    firma = suma / n
    firma = firma - firma.mean()
    firma = firma / (np.linalg.norm(firma) + 1e-12)
    return dict(firma=firma, contraste=float(np.median(sds)) if len(sds) else 1.0,
                n=int(n))


def aprender_firma(piezas, canal: str, h: int):
    """Firma promedio del límite en un filtro, y el contraste típico (la
    desviación local del perfil en los límites marcados), que sirve para no
    confundir una zona lisa con ruido que casualmente se parece a la firma.
    Devuelve None si no hay límites suficientes."""
    suma, n, sds = np.zeros(2 * h + 1), 0, []
    for pz in piezas:
        w = _ventanas(pz["perfiles"][canal], pz["limites"], h)
        suma += w.sum(axis=0)
        n += len(w)
        sds.append(_sd_en_limites(pz["perfiles"][canal], pz["limites"], h))
    return _firma_de(suma, n, np.concatenate(sds) if sds else np.array([]))


def puntaje(perfiles: dict, firmas: dict, peso_contraste: float):
    """Parecido combinado de los filtros del modelo, de −1 a 1.

    Donde la madera casi no cambia (desviación local menor que
    `peso_contraste` veces la típica de un límite), el parecido se rebaja en
    proporción: una zona lisa con algo de ruido puede parecerse a la firma
    por casualidad, y sin esto se llenaba de límites falsos.
    """
    total = None
    for canal, f in firmas.items():
        par, sd = correlacion(perfiles[canal], f["firma"])
        if peso_contraste > 0:
            par = par * np.minimum(1.0, sd / (peso_contraste * f["contraste"]))
        total = par if total is None else total + par
    return total / max(1, len(firmas))


def picos(puntaje_: np.ndarray, umbral: float, dist_min: float):
    """Posiciones (muestras) y alturas de los máximos de parecido sobre el
    umbral, separados al menos `dist_min` muestras."""
    s = np.nan_to_num(puntaje_, nan=-1.0)
    pk, pr = find_peaks(s, height=float(umbral), distance=max(1, int(dist_min)))
    return pk.astype(float), pr["peak_heights"]


# =============================================================================
# Comparar lo detectado con lo marcado
# =============================================================================

def tolerancias(limites: np.ndarray, ppm: float) -> np.ndarray:
    """Cuán lejos puede quedar un límite detectado para contar como acierto:
    0,05 mm (al menos 3 px), pero nunca más de 45 % del anillo más angosto de
    los dos vecinos, para que no se pueda acertar el límite de al lado."""
    a = np.diff(limites)
    izq = np.concatenate([[np.inf], a])
    der = np.concatenate([a, [np.inf]])
    base = max(3.0, 0.05 * ppm) if ppm > 0 else 3.0
    return np.minimum(base, 0.45 * np.minimum(izq, der))


def emparejar(detectados, marcados, tol):
    """(aciertos, falsos, no encontrados, errores de posición de los aciertos).

    Como la tolerancia es menor que medio anillo, cada detectado cae a lo más
    en la ventana de un marcado; cada marcado se queda con su detectado más
    cercano y el resto de los detectados cuentan como falsos.
    """
    det = np.asarray(detectados, float)
    ver = np.asarray(marcados, float)
    if len(ver) == 0:
        return 0, len(det), 0, []
    if len(det) == 0:
        return 0, 0, len(ver), []
    j = np.clip(np.searchsorted(ver, det), 1, max(1, len(ver) - 1))
    if len(ver) == 1:
        k = np.zeros(len(det), dtype=int)
    else:
        izq, der = ver[j - 1], ver[j]
        k = np.where(np.abs(det - izq) <= np.abs(det - der), j - 1, j)
    e = np.abs(det - ver[k])
    ok = e <= tol[k]
    mejor = np.full(len(ver), np.inf)
    np.minimum.at(mejor, k[ok], e[ok])
    m = np.isfinite(mejor)
    tp = int(m.sum())
    return tp, len(det) - tp, len(ver) - tp, list(mejor[m])


def f1(tp, fp, fn) -> float:
    return 2.0 * tp / max(1.0, 2.0 * tp + fp + fn)


# =============================================================================
# Datos de entrenamiento
# =============================================================================

# Semianchos de la firma que se prueban, en mm. En las imágenes de prueba
# ganaron desde 0,03 mm (rodelas de anillos muy angostos, donde el límite es
# una línea fina) hasta 0,3 mm o más (sándalo, lenga), así que se prueba todo
# ese rango.
SEMIANCHOS_MM = (0.03, 0.05, 0.085, 0.13, 0.21, 0.32, 0.48, 0.7)
PESOS_CONTRASTE = (0.5, 1.0)
UMBRALES = np.round(np.arange(0.0, 0.951, 0.025), 3)
MIN_LIMITES = 20


def piezas_de_imagen(img_bgr, radios, ppm, banda, imagen="", canales=None):
    """Perfiles de todos los tramos de los radios dados, con sus límites.

    Cada pieza: imagen, radio, perfiles (filtro → arreglo, una muestra por
    píxel), limites (posición en muestras), ppm. Los tramos demasiado cortos
    para tener un límite adentro se descartan.
    """
    piezas = []
    for r in radios:
        for v, lim in tramos_de_radio(r["coords"], r["es_salto"], r.get("dir_idx", 0)):
            if lim.sum() == 0 or len(v) < 2:
                continue
            seg = np.diff(v, axis=0)
            largo = np.hypot(seg[:, 0], seg[:, 1])
            if largo.sum() < 4:
                continue
            perfiles, acum = perfiles_poligonal(img_bgr, v, banda, canales)
            # vert/acum/inicio/f: para volver de una muestra a un punto de la
            # imagen (inicio en px de la poligonal, f muestras por px).
            piezas.append(dict(imagen=imagen, radio=r["nombre"], perfiles=perfiles,
                               limites=acum[lim].astype(float), ppm=float(ppm or 0),
                               vert=v, acum=acum, inicio=0.0, f=1.0))
    return piezas


def _remuestrear(pieza, paso_mm):
    """Lleva una pieza a `paso_mm` por muestra, si su resolución es otra."""
    ppm = pieza["ppm"]
    if ppm <= 0 or abs(1.0 / ppm - paso_mm) < 1e-9:
        return pieza
    f = (1.0 / ppm) / paso_mm            # muestras nuevas por muestra vieja
    n = len(next(iter(pieza["perfiles"].values())))
    x_nuevo = np.arange(0.0, (n - 1) * f + 1e-9, 1.0) / f
    perf = {k: np.interp(x_nuevo, np.arange(n), v) for k, v in pieza["perfiles"].items()}
    return dict(pieza, perfiles=perf, limites=pieza["limites"] * f, ppm=1.0 / paso_mm,
                f=pieza.get("f", 1.0) * f)


def _grupos_validacion(piezas):
    """Cómo partir los datos para probar sin hacer trampa: por imagen si hay
    varias; si no, por radio; si hay un solo radio, por trozos de sus tramos.
    Devuelve una lista de listas de índices de piezas (al menos 2 grupos) o
    None si no se puede partir."""
    imagenes = sorted({p["imagen"] for p in piezas})
    if len(imagenes) >= 2:
        return [[i for i, p in enumerate(piezas) if p["imagen"] == im] for im in imagenes], "imagen"
    radios = sorted({p["radio"] for p in piezas})
    if len(radios) >= 2:
        return [[i for i, p in enumerate(piezas) if p["radio"] == r] for r in radios], "radio"
    if len(piezas) >= 2:
        k = min(4, len(piezas))
        return [list(range(j, len(piezas), k)) for j in range(k)], "tramo"
    return None, ""


# Con más imágenes que esto se juntan en este número de grupos de prueba (de
# imágenes enteras): la prueba honesta cuesta como entrenar una vez por grupo.
MAX_PLIEGUES = 6


def _juntar_pliegues(piezas, pliegues, k):
    """Junta los grupos de prueba en k, repartiendo los límites parejo; cada
    grupo original (una imagen, un radio) queda entero en uno solo."""
    peso = [sum(len(piezas[i]["limites"]) for i in p) for p in pliegues]
    nuevos, carga = [[] for _ in range(k)], [0] * k
    for g in sorted(range(len(pliegues)), key=lambda g: -peso[g]):
        d = carga.index(min(carga))
        nuevos[d] += pliegues[g]
        carga[d] += peso[g]
    return [sorted(p) for p in nuevos if p]


def _partir_pieza(pieza, partes=3):
    """Corta una pieza larga en trozos por los límites (para validar cuando
    hay un solo tramo)."""
    lim = pieza["limites"]
    if len(lim) < 2 * partes:
        return [pieza]
    cortes = [int(lim[len(lim) * j // partes]) for j in range(1, partes)]
    n = len(next(iter(pieza["perfiles"].values())))
    bordes = [0] + cortes + [n]
    out = []
    for a, b in zip(bordes[:-1], bordes[1:]):
        m = (lim >= a) & (lim < b)
        out.append(dict(pieza, radio=f"{pieza['radio']}·{len(out) + 1}",
                        perfiles={k: v[a:b] for k, v in pieza["perfiles"].items()},
                        limites=lim[m] - a,
                        inicio=pieza.get("inicio", 0.0) + a / pieza.get("f", 1.0)))
    return out


def _dist_min(piezas) -> float:
    """Separación mínima entre límites detectados: la mitad de los anillos
    más angostos marcados (percentil 2), en muestras."""
    anchos = np.concatenate([np.diff(p["limites"]) for p in piezas] or [np.array([])])
    anchos = anchos[anchos > 0]
    if len(anchos) == 0:
        return 3.0
    return max(2.0, 0.5 * float(np.percentile(anchos, 2)))


def _conteos(pz, punt, h, dist_min, umbrales):
    """Para cada umbral en una pieza: aciertos, falsos, no encontrados, suma
    de los errores de posición y número de aciertos (matriz umbrales × 5).
    Los primeros y últimos h puntos no se evalúan (la firma no cabe).

    Da lo mismo que llamar a `emparejar` con los picos sobre cada umbral,
    pero de una vez: el marcado más cercano a cada pico y su distancia no
    dependen del umbral, solo cuáles picos entran.
    """
    umbrales = np.asarray(umbrales, float)
    out = np.zeros((len(umbrales), 5))
    lo, hi = h + 1, len(punt) - h - 2
    pk, alt = picos(punt, float(np.min(umbrales)), dist_min)
    m = (pk >= lo) & (pk <= hi)
    pk, alt = pk[m], alt[m]
    lim = pz["limites"]
    tol = tolerancias(lim, pz["ppm"])
    dentro = (lim >= lo) & (lim <= hi)
    fuera = lim[~dentro]
    if len(fuera) and len(pk):
        cerca = np.min(np.abs(pk[:, None] - fuera[None, :]), axis=1) <= 3
        pk, alt = pk[~cerca], alt[~cerca]
    ver, tol = lim[dentro], tol[dentro]
    n_det = (alt[None, :] >= umbrales[:, None]).sum(axis=1)
    if len(ver) == 0 or len(pk) == 0:
        out[:, 1] = n_det
        out[:, 2] = len(ver)
        return out
    if len(ver) == 1:
        k = np.zeros(len(pk), dtype=int)
    else:
        j = np.clip(np.searchsorted(ver, pk), 1, len(ver) - 1)
        k = np.where(np.abs(pk - ver[j - 1]) <= np.abs(pk - ver[j]), j - 1, j)
    e = np.abs(pk - ver[k])
    ok = e <= tol[k]
    tp = np.zeros(len(umbrales))
    es = np.zeros(len(umbrales))
    if ok.any():
        k, e, alt_ok = k[ok], e[ok], alt[ok]
        orden = np.argsort(k, kind="stable")
        k, e, alt_ok = k[orden], e[orden], alt_ok[orden]
        inicios = np.flatnonzero(np.r_[True, k[1:] != k[:-1]])
        # error de cada pico que entra con cada umbral; el resto, infinito
        E = np.where(alt_ok[None, :] >= umbrales[:, None], e[None, :], np.inf)
        mejor = np.minimum.reduceat(E, inicios, axis=1)    # umbrales × marcados
        fin = np.isfinite(mejor)
        tp = fin.sum(axis=1).astype(float)
        es = np.where(fin, mejor, 0.0).sum(axis=1)
    out[:, 0] = tp
    out[:, 1] = n_det - tp
    out[:, 2] = len(ver) - tp
    out[:, 3] = es
    out[:, 4] = tp
    return out


# =============================================================================
# Entrenar
# =============================================================================

class Cancelado(Exception):
    pass


def entrenar(piezas, banda: int, progreso=None, cancelado=None,
             canales=None, semianchos_mm=SEMIANCHOS_MM, pesos=PESOS_CONTRASTE):
    """Busca el filtro y la firma que mejor encuentran los límites marcados.

    piezas: lo que devuelve `piezas_de_imagen` (de una o varias imágenes).
    progreso(fraccion, texto) y cancelado() son opcionales, para el diálogo.

    Devuelve un dict con:
      ranking  — un renglón por filtro, del que conviene guardar al que
                 menos: canal, f1 (la prueba honesta), f1_datos (con todas
                 las imágenes juntas: con eso se ordena), encontrados
                 (fracción de los marcados), falsos (fracción de los
                 detectados), error_mm, semiancho_mm, umbral, peso
      validacion — "imagen", "radio", "tramo" o "" (sin validación: el
                 puntaje se midió sobre los mismos datos con que aprendió)
      n_limites, n_radios, n_imagenes, paso_mm

    El puntaje de cada renglón es el de una prueba honesta: cada grupo (una
    imagen, un radio o un trozo; con más de MAX_PLIEGUES imágenes, grupos de
    imágenes enteras) se busca con la firma aprendida sin él, y con el
    semiancho, el peso y el umbral que mejor anduvieron en los *otros*
    grupos, medidos ellos también con firmas aprendidas sin el grupo que se
    prueba. Es lo que pasaría con una imagen nueva. Cada atajo se notó:
    elegir mirando también el grupo que se prueba daba hasta 0,11 de más,
    y elegir en los otros grupos con firmas que sí lo habían visto, hasta
    0,23 de más (cinco imágenes de lenga de Conguillío: 0,61 en vez de 0,38). Lo que se
    guarda (semiancho, peso, umbral) se elige con todos los grupos juntos,
    que es lo mejor que se sabe para una imagen nueva.

    El orden de la tabla (qué filtro se guarda) sale de f1_datos: cada
    grupo buscado con la firma aprendida sin él, y semiancho, peso y umbral
    elegidos con todos los grupos juntos. Ordenar por la prueba honesta
    eligió peor: con dos o tres imágenes, cada imagen con lo aprendido de
    las otras acertó 0,21 en vez de 0,51 en sándalo, 0,90 en vez de 0,93 en
    alerce y 0,82 en vez de 0,85 en las rodelas de ciprés de BBL (la
    prueba honesta usa menos datos para elegir y es más ruidosa); en el
    resto, lo mismo.

    f1_eligiendo_filtro: la prueba honesta de todo el procedimiento,
    eligiendo también el filtro así, sin mirar el grupo que se prueba. Es
    lo que cabe esperar en una imagen nueva si se guarda el primero.
    """
    canales = canales or [c for c, _ in CANALES]
    piezas = [p for p in piezas if len(p["limites"])]
    n_lim = int(sum(len(p["limites"]) for p in piezas))
    if n_lim < MIN_LIMITES:
        raise ValueError(
            f"Hay {n_lim} límites marcados en lo elegido; hacen falta al "
            f"menos {MIN_LIMITES} para aprender algo confiable.")

    # Una sola escala para todas: la de la imagen más fina.
    ppms = [p["ppm"] for p in piezas if p["ppm"] > 0]
    paso_mm = 1.0 / max(ppms) if ppms else 1.0
    piezas = [_remuestrear(p, paso_mm) for p in piezas]

    grupos, modo = _grupos_validacion(piezas)
    if grupos is None and len(piezas) == 1:
        piezas = _partir_pieza(piezas[0])
        grupos, modo = _grupos_validacion(piezas)
        modo = "tramo" if grupos else ""

    hs = sorted({max(2, int(round(s / paso_mm))) for s in semianchos_mm})
    combos = [(h, w) for h in hs for w in pesos]
    total = len(canales) * len(hs)
    pliegues = grupos if grupos else [list(range(len(piezas)))]
    if grupos and len(pliegues) > MAX_PLIEGUES:
        pliegues = _juntar_pliegues(piezas, pliegues, MAX_PLIEGUES)
    G = len(pliegues)
    nu = len(UMBRALES)
    # Qué piezas aprenden en cada caso y la separación mínima entre límites:
    #   sin_g[g]     sin el pliegue g (para probar en g);
    #   sin_gj[g][j] sin g ni j (para probar en j cuando se elige qué usar en
    #                g). Con solo dos pliegues no queda nada: se aprende sin g.
    def _sin(excl):
        idx = [i for f, p in enumerate(pliegues) if f not in excl for i in p]
        return idx, _dist_min([piezas[i] for i in idx])
    if grupos:
        sin_g = [_sin({g}) for g in range(G)]
        sin_gj = [[(_sin({g, j}) if G > 2 else sin_g[g]) if j != g else None
                   for j in range(G)] for g in range(G)]
    else:
        sin_g = [_sin(set())]
        sin_gj = [[None]]

    def _f1s(A):          # A: (..., 3) → F1 en cada posición
        tp, fp, fn = A[..., 0], A[..., 1], A[..., 2]
        return np.where(tp > 0, 2 * tp / np.maximum(1, 2 * tp + fp + fn), 0.0)

    ranking = []
    mejor_por_pliegue = []     # por filtro: (F1 al elegir, conteos de la prueba) en cada pliegue
    n = 0
    for canal in canales:
        # Para cada (semiancho, peso), cada pliegue g y cada umbral:
        #   C[g]   aciertos, falsos y no encontrados de g, buscado con la firma
        #          aprendida sin g (la prueba); E[g] suma y número de errores;
        #   I[g,j] lo mismo en j ≠ g con la firma aprendida sin g ni j, para
        #          elegir semiancho, peso y umbral para g sin mirar g.
        C = np.zeros((len(combos), G, nu, 3))
        E = np.zeros((len(combos), G, nu, 2))
        I = np.zeros((len(combos), G, G, nu, 3))
        for ih, h in enumerate(hs):
            if cancelado and cancelado():
                raise Cancelado()
            if progreso:
                progreso(n / total, f"Probando {nombre_filtro(canal)}…")
            n += 1
            # Ventanas y desviaciones de cada pieza, una vez: cada caso
            # aprende sumando las de sus piezas.
            sumas, cuantas, sds = [], [], []
            for pz in piezas:
                w = _ventanas(pz["perfiles"][canal], pz["limites"], h)
                sumas.append(w.sum(axis=0))
                cuantas.append(len(w))
                sds.append(_sd_en_limites(pz["perfiles"][canal], pz["limites"], h))

            def _probar(entren, prueba_idx, destino):
                idx, dmin = entren
                if not idx:
                    return
                firma = _firma_de(np.sum([sumas[i] for i in idx], axis=0),
                                  sum(cuantas[i] for i in idx),
                                  np.concatenate([sds[i] for i in idx]))
                if firma is None:
                    return
                for i in prueba_idx:
                    pz = piezas[i]
                    par, sd = correlacion(pz["perfiles"][canal], firma["firma"])
                    for iw, peso in enumerate(pesos):
                        punt = par * np.minimum(1.0, sd / (peso * firma["contraste"])) if peso > 0 else par
                        destino(ih * len(pesos) + iw, _conteos(pz, punt, h, dmin, UMBRALES))

            for g, prueba_idx in enumerate(pliegues):
                def _a_C(c, r, g=g):
                    C[c, g] += r[:, :3]
                    E[c, g] += r[:, 3:]
                _probar(sin_g[g], prueba_idx, _a_C)
                if G > 1:
                    for j in range(G):
                        if j == g:
                            continue
                        def _a_I(c, r, g=g, j=j):
                            I[c, g, j] += r[:, :3]
                        _probar(sin_gj[g][j], pliegues[j], _a_I)

        # Lo que se guarda: lo mejor con todos los pliegues juntos.
        F = _f1s(C.sum(1))
        jj, k = np.unravel_index(int(np.argmax(F)), F.shape)
        h, peso = combos[jj]
        # La prueba honesta: cada pliegue con lo que mejor anduvo en los
        # otros, aprendiendo también sin él.
        tot, err, elegidos, mejores = np.zeros(3), np.zeros(2), [], []
        for g in range(G):
            Fo = _f1s(I[:, g].sum(1)) if G > 1 else F
            jg, kg = np.unravel_index(int(np.argmax(Fo)), Fo.shape)
            tot += C[jg, g, kg]
            err += E[jg, g, kg]
            elegidos.append(dict(h=int(combos[jg][0]), peso=float(combos[jg][1]),
                                 umbral=float(UMBRALES[kg])))
            mejores.append((float(Fo[jg, kg]), C[jg, g, kg].copy()))
        mejor_por_pliegue.append(mejores)
        tp, fp, fn = tot
        ranking.append(dict(
            canal=canal, h=int(h), semiancho_mm=h * paso_mm, peso=float(peso),
            umbral=float(UMBRALES[k]), f1=float(f1(tp, fp, fn)),
            f1_datos=float(F[jj, k]),
            encontrados=float(tp / max(1, tp + fn)),
            falsos=float(fp / max(1, tp + fp)),
            error_mm=float(err[0] / err[1] * paso_mm) if err[1] else float("nan"),
            aciertos=int(tp), n_falsos=int(fp), no_encontrados=int(fn),
            pliegues=elegidos))
    # Eligiendo también el filtro sin mirar el pliegue que se prueba: lo que
    # cabe esperar en una imagen nueva si se guarda el primero de la tabla.
    tot = np.zeros(3)
    for g in range(G):
        tot += max((m[g] for m in mejor_por_pliegue), key=lambda x: x[0])[1]
    ranking.sort(key=lambda r: (-r["f1_datos"], -r["f1"]))
    if progreso:
        progreso(1.0, "Listo.")
    return dict(
        ranking=ranking, piezas=piezas, pliegues=pliegues, paso_mm=paso_mm,
        banda=int(banda), validacion=modo, n_limites=n_lim,
        f1_eligiendo_filtro=float(f1(*tot)) if grupos else float("nan"),
        n_radios=len({(p["imagen"], p["radio"].split("·")[0]) for p in piezas}),
        n_imagenes=len({p["imagen"] for p in piezas}),
        dist_min_mm=_dist_min(piezas) * paso_mm)


def modelo_desde_ranking(res: dict, renglon: dict, imagenes=()) -> dict:
    """Lo aprendido para un filtro, listo para guardar en el perfil: la firma
    se vuelve a aprender con TODOS los datos (la validación solo sirvió para
    medir y para elegir el umbral)."""
    firma = aprender_firma(res["piezas"], renglon["canal"], renglon["h"])
    return {
        "version": 1,
        "canal": renglon["canal"],
        "firma": [round(float(x), 5) for x in firma["firma"]],
        "contraste": round(float(firma["contraste"]), 4),
        "paso_mm": float(res["paso_mm"]),
        "semiancho_mm": float(renglon["semiancho_mm"]),
        "peso_contraste": float(renglon["peso"]),
        "umbral": float(renglon["umbral"]),
        "dist_min_mm": float(res["dist_min_mm"]),
        "banda_px": int(res["banda"]),
        "fecha": date.today().isoformat(),
        "n_limites": int(res["n_limites"]),
        "n_radios": int(res["n_radios"]),
        "n_imagenes": int(res["n_imagenes"]),
        "imagenes": [os.path.basename(i) for i in imagenes][:50],
        "validacion": res["validacion"],
        "f1": round(float(renglon["f1"]), 4),
        "encontrados": round(float(renglon["encontrados"]), 4),
        "falsos": round(float(renglon["falsos"]), 4),
        "error_mm": (round(float(renglon["error_mm"]), 4)
                     if np.isfinite(renglon["error_mm"]) else None),
        "ranking": [{"canal": r["canal"], "f1": round(float(r["f1"]), 4)}
                    for r in res["ranking"]],
    }


# =============================================================================
# Usar lo aprendido en una imagen nueva
# =============================================================================

def firma_a_escala(modelo: dict, ppm: float):
    """La firma del modelo llevada a los píxeles de otra imagen.
    Devuelve (firma, semiancho en px)."""
    f = np.asarray(modelo["firma"], float)
    paso = float(modelo.get("paso_mm") or 0) or (1.0 / ppm if ppm > 0 else 1.0)
    h0 = len(f) // 2
    if ppm <= 0 or abs(1.0 / ppm - paso) < 1e-9:
        return f, h0
    paso_t = 1.0 / ppm
    h = max(2, int(round(h0 * paso / paso_t)))
    x0 = (np.arange(len(f)) - h0) * paso
    xt = (np.arange(2 * h + 1) - h) * paso_t
    ft = np.interp(xt, x0, f)
    ft -= ft.mean()
    ft /= np.linalg.norm(ft) + 1e-12
    return ft, h


def detectar_en_linea(img_bgr, p1, p2, modelo: dict, ppm: float,
                      med_a_cor: bool = True, banda: int | None = None):
    """Busca los límites entre p1 y p2 con lo aprendido.

    med_a_cor: si p1→p2 va de la médula hacia la corteza. Importa: la firma
    de muchas especies no es simétrica (madera tardía oscura que termina de
    golpe en la temprana clara) y aplicada al revés pone cada límite unos
    píxeles corrido.

    Devuelve un dict con:
      distancias — posición de cada muestra desde p1, en px
      perfil     — el filtro del modelo a lo largo de la línea (0–255)
      puntaje    — parecido con la firma (−1 a 1)
      picos, alturas — todos los máximos de parecido entre p1 y p2 (para
                   que la vista previa filtre por umbral sin recalcular)
      umbral, dist_min_px, canal
    """
    canal = modelo["canal"]
    banda = int(modelo.get("banda_px", 5) if banda is None else banda)
    firma, h = firma_a_escala(modelo, ppm)
    if not med_a_cor:
        firma = firma[::-1].copy()
    x0, y0 = map(float, p1)
    x1, y1 = map(float, p2)
    largo = math.hypot(x1 - x0, y1 - y0)
    vacio = dict(distancias=np.array([]), perfil=np.array([]), puntaje=np.array([]),
                 picos=np.array([]), alturas=np.array([]), umbral=float(modelo["umbral"]),
                 dist_min_px=0.0, canal=canal)
    if largo < 2:
        return vacio
    ux, uy = (x1 - x0) / largo, (y1 - y0) / largo
    # La línea se alarga un semiancho por lado: así los límites pegados a
    # los clics también tienen la firma entera alrededor.
    vert = np.array([[x0 - h * ux, y0 - h * uy], [x1 + h * ux, y1 + h * uy]])
    perfiles, _ = perfiles_poligonal(img_bgr, vert, banda, [canal])
    p = perfiles[canal]
    dist = np.arange(len(p), dtype=float) - h
    punt = puntaje(perfiles, {canal: dict(firma=firma, contraste=modelo.get("contraste", 1.0))},
                   float(modelo.get("peso_contraste", 0.5)))
    dmin = max(2.0, float(modelo.get("dist_min_mm", 0.0)) * ppm) if ppm > 0 else 3.0
    pk, alt = picos(punt, -1.0, dmin)
    d = pk - h
    m = (d >= 0) & (d <= largo)
    return dict(distancias=dist, perfil=p, puntaje=punt, picos=d[m], alturas=alt[m],
                umbral=float(modelo["umbral"]), dist_min_px=dmin, canal=canal)


# =============================================================================
# Para mostrar el resultado
# =============================================================================

def punto_en_pieza(pieza, s: float):
    """Punto (x, y) de la imagen que corresponde a la muestra s de la pieza."""
    d = pieza.get("inicio", 0.0) + float(s) / pieza.get("f", 1.0)
    acum, v = pieza["acum"], pieza["vert"]
    k = int(np.clip(np.searchsorted(acum, d, side="right") - 1, 0, len(v) - 2))
    largo = acum[k + 1] - acum[k]
    t = 0.0 if largo <= 0 else (d - acum[k]) / largo
    return (float(v[k, 0] + t * (v[k + 1, 0] - v[k, 0])),
            float(v[k, 1] + t * (v[k + 1, 1] - v[k, 1])))


def _clasificar(det, ver, tol):
    """Como emparejar, pero dice cuáles: (detectados que aciertan, falsos,
    marcados no encontrados), como arreglos de posiciones."""
    det = np.asarray(det, float)
    ver = np.asarray(ver, float)
    if len(ver) == 0 or len(det) == 0:
        return np.array([]), det, ver
    if len(ver) == 1:
        k = np.zeros(len(det), dtype=int)
    else:
        j = np.clip(np.searchsorted(ver, det), 1, len(ver) - 1)
        k = np.where(np.abs(det - ver[j - 1]) <= np.abs(det - ver[j]), j - 1, j)
    e = np.abs(det - ver[k])
    ok = e <= tol[k]
    mejor = np.full(len(ver), np.inf)
    np.minimum.at(mejor, k[ok], e[ok])
    gana = ok & (e <= mejor[k])
    # si dos detectados empatan para el mismo marcado, gana el primero
    vistos, acierto = set(), np.zeros(len(det), bool)
    for i in np.flatnonzero(gana):
        if k[i] not in vistos:
            vistos.add(k[i])
            acierto[i] = True
    encontrado = np.zeros(len(ver), bool)
    encontrado[list(vistos)] = True
    return det[acierto], det[~acierto], ver[~encontrado]


def detecciones_validadas(res: dict, renglon: dict):
    """Lo que habría marcado DPI en cada pieza con ese filtro, aprendiendo
    sin la imagen (o el radio) de la pieza, como en la validación.

    Devuelve una lista paralela a res["piezas"] de dicts con aciertos, falsos
    y perdidos (posiciones en muestras), o None en las piezas no evaluadas.
    """
    piezas = res["piezas"]
    grupos, _ = _grupos_validacion(piezas)
    pliegues = res.get("pliegues") or (grupos if grupos else [list(range(len(piezas)))])
    canal = renglon["canal"]
    elegidos = renglon.get("pliegues") or []
    out = [None] * len(piezas)
    for g, prueba_idx in enumerate(pliegues):
        # Cada grupo con lo que se eligió sin mirarlo, como en la prueba.
        e = elegidos[g] if g < len(elegidos) else renglon
        h, peso, umbral = int(e["h"]), float(e["peso"]), float(e["umbral"])
        excl = set(prueba_idx) if grupos else set()
        entren = [p for i, p in enumerate(piezas) if i not in excl]
        firma = aprender_firma(entren, canal, h)
        if firma is None:
            continue
        dmin = _dist_min(entren)
        for i in prueba_idx:
            pz = piezas[i]
            punt = puntaje(pz["perfiles"], {canal: firma}, peso)
            lo, hi = h + 1, len(punt) - h - 2
            pk, _ = picos(punt, umbral, dmin)
            pk = pk[(pk >= lo) & (pk <= hi)]
            lim = pz["limites"]
            tol = tolerancias(lim, pz["ppm"])
            dentro = (lim >= lo) & (lim <= hi)
            fuera = lim[~dentro]
            if len(fuera) and len(pk):
                pk = pk[np.min(np.abs(pk[:, None] - fuera[None, :]), axis=1) > 3]
            a, f, p = _clasificar(pk, lim[dentro], tol[dentro])
            out[i] = dict(aciertos=a, falsos=f, perdidos=p)
    return out


def ventanas_del_filtro(res: dict, renglon: dict):
    """Las ventanas normalizadas alrededor de cada límite marcado, para
    dibujar cómo se ve un límite en ese filtro. (x en mm, matriz n × largo)"""
    h = renglon["h"]
    v = [_ventanas(pz["perfiles"][renglon["canal"]], pz["limites"], h)
         for pz in res["piezas"]]
    x = (np.arange(2 * h + 1) - h) * res["paso_mm"]
    return x, (np.vstack(v) if v else np.zeros((0, 2 * h + 1)))
