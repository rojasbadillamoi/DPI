"""
MoiCedrus — DPI · Localización del año exacto del error de datación
====================================================================

Reproduce el procedimiento manual del dendrocronólogo: tomar la serie, irla
moviendo año por año contra la cronología, quedarse con el tramo que ya
correlaciona bien y seguir moviendo solo el tramo que falla. El resultado es
el año preciso donde se rompe la correlación y cuántos anillos faltan o
sobran a cada lado.

Diferencia con `diagnosticar_datacion`
--------------------------------------
Aquel evalúa ventanas de largo fijo y cada una vota por su cuenta cuál es su
mejor desfase; después agrupa las ventanas vecinas que coinciden. Su
resolución no puede ser mejor que el largo de la ventana, y con ventanas
cortas la correlación se vuelve ruidosa: en las pruebas detectaba residuos de
ocho años pero no de cuatro.

Acá el año del quiebre es el PARÁMETRO que se estima, no un subproducto. Para
cada año candidato `b` y cada desfase `k` se evalúa la partición completa:
el tramo desde `b` en adelante alineado a desfase 0, y el tramo anterior a
`b` alineado a desfase `k`. Se elige la combinación que maximiza la
correlación conjunta. Como cada lado usa TODOS sus datos, la estimación del
año no depende del largo de ninguna ventana.

Costo
-----
Ingenuamente sería O(años × desfases × largo). Con las sumas acumuladas de
`modulo_cofecha_nucleo` cada partición se evalúa en tiempo constante, así que
el total queda en O(años × desfases): unos milisegundos para una serie de
varios siglos y ±10 años de desfase.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

import modulo_cofecha_nucleo as _nuc

# Cuántos anillos de más o de menos busca el localizador en un mismo año. Es el
# «Máx corr» del panel de Co-datación, que el usuario puede subir. Hasta
# ahora el localizador buscaba siempre ±10 aunque el panel dijera 3. Medido en
# las seis cronologías del artículo (Validacion/maximo_localizador/), buscar
# ±3 baja las falsas alarmas de 5,5 a 4,7 % y el signo acierta 4 a 7 puntos
# más; con ±10, 78 de 550 series con UN anillo ausente recibían una zona que
# pedía más de 3. Los errores simulados allí son de 1 a 3 anillos.
MAX_DESFASE_DEFECTO = 3
# Para avisar de un error mayor que el máximo (ver el final de
# `informe_quiebre`): hasta dónde se mira y cuánta ganancia más hace falta.
BUSQUEDA_AMPLIA = 10
MARGEN_ERROR_MAYOR = 0.06

def _alinear(serie_std: pd.Series, crono_std: pd.Series):
    """Deja serie y cronología sobre una grilla común de años, sin huecos."""
    a = pd.to_numeric(serie_std, errors="coerce").dropna().sort_index()
    b = pd.to_numeric(crono_std, errors="coerce").dropna().sort_index()
    if a.empty or b.empty:
        return None
    y0 = int(min(a.index.min(), b.index.min())) - 12
    y1 = int(max(a.index.max(), b.index.max())) + 12
    anios = np.arange(y0, y1 + 1, dtype=np.int64)
    x = np.full(anios.size, np.nan)
    y = np.full(anios.size, np.nan)
    x[np.asarray(a.index, dtype=np.int64) - y0] = a.to_numpy(dtype=float)
    y[np.asarray(b.index, dtype=np.int64) - y0] = b.to_numpy(dtype=float)
    return anios, x, y


def _acumulados_por_desfase(x, y, max_desfase):
    """Sumas acumuladas del par para cada desfase, listas para combinar."""
    n = x.size
    acum = {}
    for k in range(-max_desfase, max_desfase + 1):
        yy = np.full(n, np.nan)
        if k >= 0:
            if n - k > 0:
                yy[:n - k] = y[k:]
        else:
            yy[-k:] = y[:n + k]
        acum[k] = _nuc.AcumuladosPar(x, yy)
    return acum


def tramo_minimo(n_anios: int) -> int:
    """Años mínimos que debe tener cada tramo de la partición.

    Un valor fijo no sirve para todos los largos, y era la causa de que el
    roble rindiera mal: sus series tienen 84-150 anillos y exigirles 15 años a
    cada lado dejaba poco material para estimar la partición.

    La regla es una décima parte de la serie, entre 10 y 30 años. Medido sobre
    las cuatro especies, borrando un anillo en un año conocido:

                        roble          ciprés         lenga
                     zona  top5      zona  top5     zona  top5
        fijo 15       91%   82%      100%   64%      95%   50%
        fijo 12      100%   91%      100%   55%     100%   55%
        n/10         100%   91%      100%   68%     100%   55%

    La regla adaptativa iguala o supera al mejor valor fijo en las cuatro:
    las series cortas necesitan tramos chicos para tener dos tramos, y las
    largas se benefician de tramos grandes porque estabilizan la correlación.
    """
    return int(np.clip(n_anios // 10, 10, 30))


def localizar_quiebre(serie_std: pd.Series, crono_std: pd.Series,
                       max_desfase: int = MAX_DESFASE_DEFECTO, min_tramo: int | None = None,
                       margen_r: float = 0.0):
    """Busca el año exacto donde se rompe la correlación.

    Devuelve un diccionario con:

      anio          año donde aplicar la corrección (último del tramo mal
                    fechado); es el argumento que espera `aplicar_correccion`
      anio_quiebre  primer año del tramo bien fechado (= anio + 1)
      delta         cuántos anillos insertar (+) o quitar (−) en `anio`
      confiable     siempre False aquí; lo deciden `informe_quiebre` y
                    `mapa_de_quiebres` con un nulo, porque sin él no hay
                    forma de saber si la ganancia supera al azar
      r             correlación conjunta con la partición aplicada
      r_sin_quiebre correlación sin partir (todo a desfase 0)
      ganancia      r − r_sin_quiebre
      n_izq, n_der  años efectivos a cada lado
      perfil        lista (año, mejor r) para graficar la nitidez del quiebre
      nitidez       cuántos años alrededor del óptimo quedan dentro de
                    margen_r; 1 significa que el año está determinado

    Convención de signos: el tramo RECIENTE (desde `anio` en adelante) se
    toma como bien fechado y queda a desfase 0; el tramo ANTIGUO es el que se
    mueve. Es lo correcto para una serie fechada desde la corteza. Un desfase
    k > 0 del tramo antiguo significa que a la serie le FALTAN k anillos
    antes de `anio` (delta = +k).
    """
    vacio = {"anio": None, "delta": 0, "r": float("nan"),
             "r_sin_quiebre": float("nan"), "ganancia": float("nan"),
             "n_izq": 0, "n_der": 0, "perfil": [], "nitidez": 0}
    al = _alinear(serie_std, crono_std)
    if al is None:
        return vacio
    anios, x, y = al
    if min_tramo is None:
        min_tramo = tramo_minimo(int(np.isfinite(x).sum()))
    acum = _acumulados_por_desfase(x, y, max_desfase)

    hay = np.isfinite(x)
    if hay.sum() < 2 * min_tramo + 5:
        return vacio
    pos = np.flatnonzero(hay)
    i0, i1 = int(pos[0]), int(pos[-1]) + 1

    r_base, _n = acum[0].r(i0, i1)

    # Índices candidatos de quiebre: hay que dejar min_tramo años con dato
    # a cada lado. Se recorre sobre el acumulado de datos presentes para no
    # proponer cortes en huecos.
    presentes = np.cumsum(hay.astype(int))
    total = presentes[i1 - 1] - (presentes[i0 - 1] if i0 > 0 else 0)
    if total < 2 * min_tramo:
        return vacio

    # Todas las particiones y todos los desfases a la vez. Antes eran dos
    # bucles de Python (año × desfase) y se llevaban casi todo el tiempo: unos
    # 70 ms por serie de 500 años, que el nulo de colección multiplica por
    # cada serie del sitio. Las cuentas son las mismas, en el mismo orden, y
    # el resultado es idéntico bit a bit (comprobado sobre los 2454 casos del
    # benchmark y sus colecciones); también los empates, porque `nanargmax`
    # se queda con el PRIMER máximo, igual que el `>` estricto de antes.
    base = presentes[i0 - 1] if i0 > 0 else 0
    bs = np.arange(i0 + 1, i1)
    izq_n = presentes[bs - 1] - base
    bs = bs[(izq_n >= min_tramo) & (total - izq_n >= min_tramo)]
    if bs.size == 0:
        return vacio
    a0_ = acum[0]
    d_n = a0_.n[i1] - a0_.n[bs]
    d_sx = a0_.sx[i1] - a0_.sx[bs]
    d_sy = a0_.sy[i1] - a0_.sy[bs]
    d_sxx = a0_.sxx[i1] - a0_.sxx[bs]
    d_syy = a0_.syy[i1] - a0_.syy[bs]
    d_sxy = a0_.sxy[i1] - a0_.sxy[bs]
    ks = [k for k in range(-max_desfase, max_desfase + 1) if k != 0]
    R = np.full((len(ks), bs.size), np.nan)
    N_izq = np.zeros((len(ks), bs.size))
    with np.errstate(divide="ignore", invalid="ignore"):
        for j, k in enumerate(ks):
            A = acum[k]
            i_n = A.n[bs] - A.n[i0]
            n = (0.0 + i_n) + d_n
            sx = (0.0 + (A.sx[bs] - A.sx[i0])) + d_sx
            sy = (0.0 + (A.sy[bs] - A.sy[i0])) + d_sy
            sxx = (0.0 + (A.sxx[bs] - A.sxx[i0])) + d_sxx
            syy = (0.0 + (A.syy[bs] - A.syy[i0])) + d_syy
            sxy = (0.0 + (A.sxy[bs] - A.sxy[i0])) + d_sxy
            vx = sxx - sx * sx / n
            vy = syy - sy * sy / n
            r = (sxy - sx * sy / n) / np.sqrt(vx * vy)
            ok = ((i_n >= min_tramo) & (d_n >= min_tramo) & (n >= 5)
                  & (vx > 0) & (vy > 0) & np.isfinite(r))
            R[j, ok] = r[ok]
            N_izq[j] = i_n
    validas = np.isfinite(R).any(axis=0)
    if not validas.any():
        return vacio
    bs, R, N_izq, d_n = bs[validas], R[:, validas], N_izq[:, validas], d_n[validas]
    jk = np.nanargmax(R, axis=0)
    cols = np.arange(bs.size)
    r_b = R[jk, cols]
    perfil = [(int(anios[b]), float(rr), int(ks[j]))
              for b, rr, j in zip(bs, r_b, jk)]
    m = int(np.argmax(r_b))
    mejor = (float(r_b[m]), int(ks[jk[m]]), int(N_izq[jk[m], m]),
             int(d_n[m]), int(bs[m]))

    if mejor is None:
        return vacio

    r, k, n_izq, n_der, b = mejor
    # Nitidez: cuántos años candidatos quedan a menos de `margen_r` del
    # óptimo. Si son muchos, el año no está determinado y hay que informarlo
    # como rango en vez de como año único.
    if margen_r <= 0:
        margen_r = 0.01
    cerca = [a for a, rr, _kk in perfil if rr >= r - margen_r]

    # Ganancia bruta. Por sí sola NO dice nada: esta búsqueda explora unos
    # 21 desfases por cientos de años candidatos y por puro azar consigue
    # ganancias de 0,12 a 0,22 en series bien fechadas. Quien decide si el
    # año es creíble es el nulo: de preferencia el de colección, que corre
    # esta misma búsqueda sobre las otras series fechadas del sitio (ver
    # `nulo_de_coleccion`).
    #
    # Por eso `confiable` sale SIEMPRE en False desde aquí: antes había un
    # umbral fijo de 0,01 que marcaba como creíble casi cualquier cosa, y
    # dejarlo puesto era una trampa para quien llamara a esta función suelta.
    ganancia = (r - r_base) if np.isfinite(r_base) else float("nan")
    confiable = False

    # CONVENCIÓN, verificada contra 120 series con el año conocido:
    #   b  = primer año del tramo BIEN fechado (el reciente, a desfase 0)
    #   b-1 = último año del tramo mal fechado, que es DONDE va la corrección
    # El anillo que falta está justo antes del quiebre, no en él: sin este
    # ajuste la estimación salía sesgada exactamente +1 año en 48 de 60 casos.
    #
    # Signo: k es cuánto hay que MOVER el tramo antiguo. Si el tramo antiguo
    # calza corrido -1 año, es porque a la serie le falta un anillo ahí, así
    # que la corrección es INSERTAR: delta = -k.
    return {
        "anio_quiebre": int(anios[b]),
        "anio": int(anios[b]) - 1,
        "delta": int(-k),
        "r": float(r),
        "r_sin_quiebre": float(r_base),
        "ganancia": float(r - r_base) if np.isfinite(r_base) else float("nan"),
        "n_izq": n_izq, "n_der": n_der,
        "perfil": perfil,
        "nitidez": len(cerca),
        "confiable": confiable,
        "rango": (min(cerca), max(cerca)) if cerca else None,
    }


def mapa_de_quiebres(serie_std: pd.Series, crono_std: pd.Series,
                      max_desfase: int = MAX_DESFASE_DEFECTO, min_tramo: int | None = None,
                      max_quiebres: int = 3, ganancia_minima: float = 0.02,
                      n_nulo: int = 40, coleccion: dict | None = None,
                      excluir: str | None = None,
                      arboles: dict | None = None, largo_segmento: int = 50,
                      nulo: dict | None = None, indices: dict | None = None):
    """Aplica `localizar_quiebre` en cascada sobre el tramo que sigue fallando.

    Es el procedimiento manual completo: se fija el tramo que ya calza, se
    corrige el que no, y se vuelve a mirar por si queda otro error más atrás.
    Se detiene cuando un quiebre nuevo no mejora la correlación al menos
    `ganancia_minima`, o cuando ya no quedan años suficientes.

    Cada quiebre se califica con el MISMO nulo que `informe_quiebre` (desde
    la 2.6.0, `nulo_sin_fuga`, que se puede pasar ya calculado) y en el
    mismo orden de preferencia: el de colección si hay al menos nueve series
    fechadas además de la evaluada; las sustitutas si no las hay y
    `n_nulo > 0`; ninguno en otro caso, y entonces `confiable` queda en False.
    Antes usaba `evaluar_con_nulo`, el de la cronología rotada, que medido
    sobre 69 series detectaba 1 error de 69: la cascada nunca marcaba nada
    como confiable y sus candidatas quedaban siempre al final de la lista.

    El umbral de colección se mide UNA vez y sirve para toda la cascada,
    porque lo que mide —cuánto gana esta búsqueda en una serie bien fechada
    del sitio— no cambia entre el primer quiebre y el segundo.

    Devuelve la lista de quiebres, del más reciente al más antiguo, con el
    desfase ACUMULADO que hay que aplicar antes de cada uno.
    """
    s = pd.to_numeric(serie_std, errors="coerce").dropna().sort_index()
    kw = {"max_desfase": max_desfase, "min_tramo": min_tramo}
    if nulo is None and coleccion and len(coleccion) >= 9:
        nulo = nulo_sin_fuga(coleccion, arboles=arboles, excluir=excluir,
                             largo_segmento=largo_segmento,
                             max_desfase=max_desfase, min_tramo=min_tramo,
                             indices=indices)

    quiebres = []
    acumulado = 0
    for _ in range(max_quiebres):
        if nulo is not None:
            q = evaluar_con_coleccion(s, crono_std, coleccion,
                                      excluir=excluir, nulo=nulo, **kw)
        elif n_nulo and n_nulo > 0:
            q = evaluar_con_sustitutas(s, crono_std, n_nulo=n_nulo, **kw)
        else:
            q = localizar_quiebre(s, crono_std, **kw)
        if q["anio"] is None or not np.isfinite(q["ganancia"]):
            break
        if q["ganancia"] < ganancia_minima:
            break
        acumulado += q["delta"]
        q["delta_acumulado"] = acumulado
        quiebres.append(q)
        # Corregir el tramo antiguo y volver a buscar más atrás
        idx = s.index.to_numpy(np.int64)
        nuevo = np.where(idx <= q["anio"], idx - q["delta"], idx)
        s = pd.Series(s.to_numpy(dtype=float), index=nuevo).sort_index()
        s = s[~s.index.duplicated(keep="first")]
    return quiebres


def evaluar_con_nulo(serie_std: pd.Series, crono_std: pd.Series,
                      n_nulo: int = 40, percentil: float = 95.0,
                      semilla: int = 0, **kwargs) -> dict:
    """Localiza el quiebre y decide si es creíble comparándolo con el azar.

    YA NO LA USA EL PROGRAMA. Se conserva para poder reproducir la
    comparación de los tres nulos: sobre 69 series detectó 1 error de 69,
    contra 55 del nulo de colección. Ver `nulo_de_coleccion`.

    POR QUÉ HACE FALTA
    ------------------
    `localizar_quiebre` explora unos 21 desfases × varios cientos de años
    candidatos, o sea del orden de miles de configuraciones. Con esa libertad
    SIEMPRE encuentra una partición que sube la correlación, aunque la serie
    esté perfectamente fechada. Medido en las colecciones reales de ciprés y
    de lenga, la ganancia máxima obtenida por puro azar promedia 0,12–0,22 y
    su percentil 95 llega a 0,41. Un umbral fijo de 0,01 —el que tenía— daba
    por buena cualquier cosa: marcaba error en una de cada tres series
    correctamente fechadas.

    CÓMO SE CONSTRUYE EL NULO
    -------------------------
    Se corre exactamente la misma búsqueda, con la misma libertad, contra la
    cronología rotada circularmente un número grande de años al azar. Eso
    conserva la autocorrelación y la varianza de la cronología, pero destruye
    la correspondencia temporal, así que cualquier quiebre que aparezca es por
    azar. La ganancia real se compara con esa distribución.

    Es la misma lógica de nulo con la misma libertad de ajuste que usamos para
    las series de Juan Fernández: sin ella, la búsqueda se evalúa contra un
    umbral que no tiene nada que ver con lo que consigue el azar.

    Devuelve el diccionario de `localizar_quiebre` más:
      umbral_nulo   ganancia en el percentil pedido de la distribución nula
      ganancia_nula ganancia media del azar
      p_valor       fracción del nulo que iguala o supera la ganancia real
      confiable     True solo si la ganancia real supera el umbral del nulo
    """
    q = localizar_quiebre(serie_std, crono_std, **kwargs)
    q["umbral_nulo"] = float("nan")
    q["ganancia_nula"] = float("nan")
    q["p_valor"] = float("nan")
    if q.get("anio") is None or not np.isfinite(q.get("ganancia", np.nan)):
        q["confiable"] = False
        return q

    c = pd.to_numeric(crono_std, errors="coerce").dropna().sort_index()
    v = c.to_numpy(dtype=float)
    idx = c.index.to_numpy()
    if v.size < 100:
        q["confiable"] = False
        return q

    rng = np.random.default_rng(semilla)
    minimo = max(40, v.size // 10)
    ganancias = []
    for _ in range(int(n_nulo)):
        k = int(rng.integers(minimo, max(minimo + 1, v.size - minimo)))
        falsa = pd.Series(np.roll(v, k), index=idx)
        qn = localizar_quiebre(serie_std, falsa, **kwargs)
        g = qn.get("ganancia", np.nan)
        if np.isfinite(g):
            ganancias.append(float(g))

    if len(ganancias) < 10:
        q["confiable"] = False
        return q

    g = np.asarray(ganancias)
    umbral = float(np.percentile(g, percentil))
    q["umbral_nulo"] = umbral
    q["ganancia_nula"] = float(g.mean())
    q["p_valor"] = float((g >= q["ganancia"]).mean())
    # Se exige superar al azar Y que el óptimo no sea una meseta.
    q["confiable"] = bool(q["ganancia"] > umbral and q.get("nitidez", 99) <= 6)
    return q


# Criterios para ordenar los años de la zona compatible. «probabilidad» es el
# de omisión desde la 2.6.0: con las seis cronologías de validación deja el
# año verdadero entre los cinco primeros más veces que los otros cuando el
# error está en el tipo de año donde ocurre. «ancho» es el de la 2.5.0.
ORDENES_CANDIDATAS = {
    "ancho": "por ancho en la cronología",
    "correlacion": "por la correlación que deja la corrección",
    "probabilidad": "por probabilidad (correlación y ancho)",
    "anio": "por año, de la corteza hacia la médula",
}
ORDEN_CANDIDATAS_DEFECTO = "probabilidad"
# Cuánto pesa el ancho frente a la correlación en el orden por probabilidad,
# según el tipo de error. Ajustados con las seis cronologías del artículo,
# dejando cada vez una fuera (Validacion/orden_candidatas_*.py). El falso pesa
# la mitad porque «año ancho» es cualquier año sobre la media, la mitad de la
# cronología, y eso informa poco; «año estrecho» es el cuarto más estrecho.
#
# Medido con el error en el tipo de año donde ocurre, el año verdadero queda
# entre los cinco primeros en el 76 % de los ausentes y el 69 % de los falsos,
# contra 59 y 64 % ordenando por correlación y 51 y 40 % por ancho. Con el
# error puesto al azar gana la correlación sola (61 %): el ancho ayuda solo
# cuando el error está donde la madera lo hace esperable.
PESO_ANCHO_AUSENTE = 0.10
PESO_ANCHO_FALSO = 0.05


def _probabilidades_zona(r, afinidad, z_max, se, peso_ancho):
    """Peso relativo de cada año de la zona, para ordenarlos.

    Combina las dos cosas que se saben de cada año candidato:
      verosimilitud  qué tan compatible es su correlación con la del óptimo.
                     En escala z de Fisher la correlación tiene error estándar
                     `se`, así que la verosimilitud relativa es
                     exp(−½·((z_max − z)/se)²): 1 en el óptimo y 0,61 en el
                     borde de la zona, que es justo un error estándar.
      prior          qué tan propio es el año del tipo de error, según su ancho
                     en la cronología: exp(peso_ancho · afinidad), con la
                     afinidad en desviaciones estándar (positiva en años
                     estrechos si falta un anillo, en años anchos si sobra).
    Con peso_ancho = 0 el orden es el de la correlación; con un peso muy alto,
    el del ancho.

    Sirve para ORDENAR, no como probabilidad que mostrar: calibrado con la
    misma validación, en promedio cuadra (dice 19 %, acierta 16 %), pero no
    discrimina —cuando dice 70 % acierta igual que cuando dice 10 %—, así que
    un porcentaje en pantalla prometería una precisión que no tiene.
    """
    r = np.asarray(r, dtype=float)
    z = np.arctanh(np.clip(r, -0.999999, 0.999999))
    log_v = -0.5 * ((z_max - z) / se) ** 2
    log_p = log_v + float(peso_ancho) * np.asarray(afinidad, dtype=float)
    log_p -= log_p.max()
    p = np.exp(log_p)
    return p / p.sum()


def informe_quiebre(serie_std: pd.Series, crono_std: pd.Series,
                     n_candidatos: int = 8, n_nulo: int = 40,
                     coleccion: dict | None = None,
                     excluir: str | None = None,
                     orden: str = ORDEN_CANDIDATAS_DEFECTO,
                     peso_ancho: float | None = None,
                     arboles: dict | None = None,
                     largo_segmento: int = 50,
                     nulo: dict | None = None,
                     indices: dict | None = None,
                     **kwargs) -> dict:
    """Entrega TODO lo que la serie permite afirmar, en vez de un año o nada.

    POR QUÉ ESTA FUNCIÓN REEMPLAZA AL CRITERIO BINARIO
    ---------------------------------------------------
    Exigir un año único obligaba al programa a callarse cuando no podía
    jugarse por uno solo, y eso dejaba fuera cuatro de cada cinco series con
    error real. Pero las tres preguntas que uno le hace a la serie no tienen
    la misma respuesta ni la misma confianza. Medido sobre series reales de
    ciprés, araucaria, roble y lenga, borrándoles un anillo en un año
    conocido:

        cuántos anillos faltan      70–100 % correcto
        el año exacto (±1)          33–53 %   — no es afirmable
        el rango contiene el año    97–100 %  con 28–54 años de ancho
        top 5 años del rango        70–93 %   contiene el año real

    Así que el informe afirma el número de anillos, entrega el rango como
    intervalo y ordena los años de ese rango por probabilidad, en vez de
    apostar a uno o quedarse mudo.

    EL INTERVALO
    ------------
    Un año candidato entra al rango si su correlación no se distingue de la
    del óptimo: se comparan en escala z de Fisher y se admite todo lo que
    quede a menos de un error estándar, 1/√(n−3). No es un umbral inventado;
    es la precisión con la que se puede medir una correlación con esos datos.

    EL ORDEN DENTRO DEL RANGO
    -------------------------
    Ni un anillo ausente ni uno falso aparecen en cualquier año. El ausente
    aparece donde el año fue extremo y el árbol casi no formó leño, es decir
    en un año ESTRECHO de la cronología; el falso es una banda intra-anual,
    que se forma dentro de un anillo de ancho normal o mayor (Rojas-Badilla
    et al. 2017). Por eso los años del rango se ordenan según el tipo de
    error: los más estrechos primero si falta un anillo, los más anchos si
    sobra. Es el razonamiento que usa el dendrocronólogo al buscar años
    puntero, y es lo que lleva el trabajo de revisar 30–50 anillos a cinco.

    Devuelve, además de todo lo de `localizar_quiebre`:
      tramos       los dos tramos con su extensión, n, r y desfase
      zona         (primer año, último año) del intervalo compatible
      candidatos   [(año, puntaje)] en el orden pedido; el puntaje es la
                   afinidad, la r, la probabilidad o el año, según `orden`
      candidatos_detalle
                   todos los años de la zona, en ese orden, con su r, índice
                   en la cronología, afinidad y probabilidad
      texto        frase lista para mostrar en la interfaz

    `orden` elige el criterio (ver ORDENES_CANDIDATAS); el de omisión es
    «probabilidad», y «ancho» reproduce la 2.5.0. `peso_ancho` solo cuenta para
    «probabilidad», y si no se da se usa el del tipo de error.

    Con colección, el veredicto sale de `nulo_sin_fuga`: `arboles` dice de
    qué árbol es cada serie de la colección, `largo_segmento` es el de los
    segmentos tipo COFECHA, `nulo` permite pasar el nulo ya calculado e
    `indices` son las series de la colección estandarizadas como la
    referencia (ver `nulo_sin_fuga`).
    """
    # El veredicto NO puede apoyarse en la significancia nominal de los
    # tramos. Esa significancia supone una correlación calculada una sola vez,
    # y acá se eligió la mejor de miles de particiones: el nivel nominal queda
    # inflado. Comprobado con una serie de ruido puro, que salía «significativa
    # al 90 %» en los dos tramos. Quien decide es el nulo con la misma
    # libertad de búsqueda; los niveles de confianza quedan para DESCRIBIR
    # cada tramo, que es para lo que sirven.
    # Prioridad de nulos, de mejor a peor:
    #   1. La colección: mide el umbral sobre las otras series fechadas.
    #      6-11 % de falsos positivos y 78-100 % de detección.
    #   2. Sustitutas sintéticas, si hay pocas series: detecta todo pero deja
    #      pasar más falsos positivos.
    #   3. Ninguno: `confiable` queda en False y el informe lo advierte.
    if coleccion and len(coleccion) >= 9:
        q = evaluar_con_coleccion(serie_std, crono_std, coleccion,
                                  excluir=excluir, nulo=nulo, arboles=arboles,
                                  largo_segmento=largo_segmento, indices=indices,
                                  **kwargs)
    elif n_nulo and n_nulo > 0:
        q = evaluar_con_sustitutas(serie_std, crono_std, n_nulo=n_nulo,
                                   **kwargs)
    else:
        q = localizar_quiebre(serie_std, crono_std, **kwargs)
    q["tramos"] = []
    q["zona"] = None
    q["candidatos"] = []
    q["candidatos_detalle"] = []
    q["veredicto"] = "sin_datos"
    q["orden"] = orden if orden in ORDENES_CANDIDATAS else ORDEN_CANDIDATAS_DEFECTO
    q["texto"] = "No hay información suficiente para evaluar el fechado."
    if q.get("anio") is None or not q.get("perfil"):
        return q

    perfil = q["perfil"]
    r_max = max(r for _a, r, _k in perfil)
    n_tot = max(q.get("n_izq", 0) + q.get("n_der", 0), 8)
    se = 1.0 / np.sqrt(max(n_tot - 3, 4))

    def _z(r):
        return float(np.arctanh(np.clip(r, -0.999999, 0.999999)))

    z_max = _z(r_max)
    # OJO: `perfil` está indexado por el AÑO DEL QUIEBRE (primer año del tramo
    # bien fechado). El año donde va la corrección —y donde está el anillo que
    # falta— es el anterior. Sin este −1 la zona y los candidatos salían
    # corridos un año respecto de `anio`.
    compatibles = [(a - 1, r) for a, r, _k in perfil if _z(r) >= z_max - se]
    if not compatibles:
        compatibles = [(q["anio"], r_max)]
    a0 = min(a for a, _ in compatibles)
    a1 = max(a for a, _ in compatibles)
    q["zona"] = (int(a0), int(a1))

    # Los dos tramos, descritos en años reales
    s = pd.to_numeric(serie_std, errors="coerce").dropna().sort_index()
    corte = q["anio_quiebre"]
    izq = s[s.index < corte]
    der = s[s.index >= corte]
    c = pd.to_numeric(crono_std, errors="coerce").dropna().sort_index()

    def _r_tramo(tramo, desfase):
        if tramo.empty:
            return float("nan"), 0
        movida = pd.Series(tramo.to_numpy(dtype=float),
                           index=tramo.index.to_numpy(np.int64) + desfase)
        com = movida.index.intersection(c.index)
        if len(com) < 5:
            return float("nan"), len(com)
        x = movida.loc[com].to_numpy(dtype=float)
        y = c.loc[com].to_numpy(dtype=float)
        if np.std(x) < 1e-12 or np.std(y) < 1e-12:
            return float("nan"), len(com)
        return float(np.corrcoef(x, y)[0, 1]), len(com)

    # El tramo antiguo se mueve -delta (delta = anillos a insertar)
    r_izq, n_izq = _r_tramo(izq, -int(q["delta"]))
    r_izq0, _ = _r_tramo(izq, 0)
    r_der, n_der = _r_tramo(der, 0)
    if not izq.empty:
        q["tramos"].append({
            "inicio": int(izq.index.min()), "fin": int(izq.index.max()),
            "n": n_izq, "r": r_izq, "r_sin_corregir": r_izq0,
            "desfase": -int(q["delta"]), "estado": "requiere corrección"})
    if not der.empty:
        q["tramos"].append({
            "inicio": int(der.index.min()), "fin": int(der.index.max()),
            "n": n_der, "r": r_der, "r_sin_corregir": r_der,
            "desfase": 0, "estado": "bien fechado"})

    # Orden de los años candidatos según el tipo de error: estrechos primero
    # si falta un anillo, anchos primero si sobra. Antes se ordenaba siempre
    # por estrechez, y para un anillo falso eso ponía primero los años menos
    # probables.
    if len(c) > 5 and float(c.std()) > 0:
        z_crono = (c - c.mean()) / c.std()
    else:
        z_crono = c * 0.0
    falta = int(q.get("delta") or 0) >= 0      # > 0 insertar, < 0 quitar
    puntuados = []
    for a, r in compatibles:
        z = float(z_crono.get(a, 0.0))
        afinidad = -z if falta else z
        puntuados.append((int(a), afinidad, float(r)))
    if peso_ancho is None:
        peso_ancho = PESO_ANCHO_AUSENTE if falta else PESO_ANCHO_FALSO
    prob = _probabilidades_zona([p[2] for p in puntuados],
                                [p[1] for p in puntuados], z_max, se,
                                peso_ancho)
    detalle = [{"anio": a, "r": rr, "afinidad": af,
                "indice": float(c.get(a, np.nan)), "probabilidad": float(pp)}
               for (a, af, rr), pp in zip(puntuados, prob)]
    criterio = q["orden"]
    # Los órdenes son estables: ante un empate queda primero el año más
    # antiguo, como antes.
    if criterio == "correlacion":
        detalle.sort(key=lambda d: -d["r"])
        puntaje = "r"
    elif criterio == "probabilidad":
        detalle.sort(key=lambda d: -d["probabilidad"])
        puntaje = "probabilidad"
    elif criterio == "anio":
        detalle.sort(key=lambda d: -d["anio"])
        puntaje = "anio"
    else:
        detalle.sort(key=lambda d: -d["afinidad"])
        puntaje = "afinidad"
    q["candidatos_detalle"] = detalle
    q["candidatos"] = [(d["anio"], d[puntaje]) for d in detalle[:n_candidatos]]
    q["se_z"] = float(se)
    q["z_max"] = float(z_max)

    # ── Calificar la correlación antes de afirmar nada ────────────────
    # El informe decía "la correlación es buena" pasara lo que pasara. Con una
    # serie que no cofecha eso producía frases como «de 2010 a 2024 la
    # correlación es buena (r = 0.08)», que es justo lo contrario de lo que
    # los datos dicen y manda al usuario a buscar un anillo inexistente.
    #
    # Pero exigir el 99 % que usa COFECHA para MARCAR segmentos es demasiado
    # duro acá: COFECHA lo usa para levantar sospechas sobre series ya
    # fechadas, mientras que este informe está orientando una revisión que
    # todavía no ha ocurrido. Así que se informan tres niveles —90, 95 y 99 %—
    # y se nombra el más alto que el tramo alcanza. Un tramo al 90 % no es
    # prueba, pero sí es una pista que vale la pena seguir.
    NIVELES = (99, 95, 90)

    def _critico(n, conf):
        if n is None or n < 5:
            return float("nan")
        alfa = (100 - conf) / 100.0
        try:
            from scipy import stats as _st
            t = _st.t.ppf(1 - alfa, n - 2)
        except Exception:
            t = {99: 2.33, 95: 1.645, 90: 1.282}[conf]
        return float(t / np.sqrt(t * t + n - 2))

    def _calificar(r, n):
        """Devuelve (texto, nivel de confianza alcanzado o 0)."""
        if r is None or not np.isfinite(r):
            return "sin datos suficientes", 0
        for conf in NIVELES:
            c = _critico(n, conf)
            if np.isfinite(c) and r >= c:
                return f"r = {r:.2f}, significativa al {conf} % (n = {n})", conf
        c90 = _critico(n, 90)
        if not np.isfinite(c90):
            return f"r = {r:.2f}, tramo muy corto para evaluarla (n = {n})", 0
        return (f"r = {r:.2f}, no alcanza el 90 % (haría falta {c90:.2f} "
                f"con n = {n})"), 0

    # Texto EXPLÍCITO sobre la acción, no solo el signo.
    #
    # COFECHA informa "+1" o "-1" y el usuario tiene que deducir si eso
    # significa agregar o quitar un anillo. Acá se dice con todas las letras.
    #
    # La convención de DPI, verificada con series a las que se les quitó o
    # duplicó un anillo conocido: delta POSITIVO significa que a la serie le
    # FALTAN anillos y hay que INSERTARLOS; delta negativo, que le SOBRAN y
    # hay que ELIMINARLOS. Coincide con COFECHA, donde un desplazamiento de
    # +1 indica un anillo ausente.
    cuantos = abs(int(q["delta"]))
    if q["delta"] > 0:
        signo = "faltan"
        accion = (f"hay que INSERTAR {cuantos} anillo(s)" if cuantos != 1
                  else "hay que INSERTAR 1 anillo")
    else:
        signo = "sobran"
        accion = (f"hay que ELIMINAR {cuantos} anillo(s)" if cuantos != 1
                  else "hay que ELIMINAR 1 anillo")
    q["accion"] = accion
    anios_txt = ", ".join(str(a) for a, _ in q["candidatos"][:5])
    if q["orden"] == "ancho":
        criterio_txt = ("los más estrechos de la cronología primero"
                        if q["delta"] > 0 else
                        "los más anchos de la cronología primero")
    else:
        criterio_txt = ORDENES_CANDIDATAS[q["orden"]]
    partes = []
    niv_der = niv_izq = 0
    if q["tramos"]:
        t = q["tramos"][-1]
        txt, niv_der = _calificar(t["r"], t["n"])
        partes.append(f"De {t['inicio']} a {t['fin']}: {txt}.")
    if len(q["tramos"]) > 1:
        t = q["tramos"][0]
        txt_c, niv_izq = _calificar(t["r"], t["n"])
        # «sube» solo si de verdad sube: con series bien fechadas la mejor
        # partición puede dejar este tramo PEOR que sin corregir, y el texto
        # decía igual que subía.
        # Se compara lo que se escribe, con dos decimales: 0,3195 → 0,3236
        # decía «r = 0.32 sin corregir, sube a r = 0.32».
        _r1 = round(float(t["r"]), 2) if np.isfinite(t["r"]) else np.nan
        _r0 = (round(float(t["r_sin_corregir"]), 2)
               if np.isfinite(t["r_sin_corregir"]) else np.nan)
        verbo = ("sube a" if np.isfinite(_r1) and np.isfinite(_r0) and _r1 > _r0
                 else "queda en" if _r1 == _r0 else "baja a")
        partes.append(
            f"De {t['inicio']} a {t['fin']}: r = {t['r_sin_corregir']:.2f} "
            f"sin corregir, {verbo} {txt_c} al correr el tramo "
            f"{abs(t['desfase'])} año(s).")

    q["nivel_der"] = niv_der
    q["nivel_izq"] = niv_izq
    q["nivel"] = min(niv_der, niv_izq) if (niv_der and niv_izq) else 0
    q["tramos_significativos"] = int(niv_der > 0) + int(niv_izq > 0)
    if not (niv_der or niv_izq):
        # Ningún tramo alcanza significancia: la serie no cofecha con esta
        # referencia y proponer un año sería inventar precisión.
        q["cofecha"] = False
        partes.append(
            "NINGÚN tramo llega siquiera al 90 %, así que esta serie no "
            "cofecha con la referencia. La corrección de abajo es lo mejor "
            "que encuentra la búsqueda, pero no tiene respaldo: no vale la "
            "pena ir a buscar el anillo. Antes conviene revisar si la "
            "referencia corresponde al sitio, si la serie está bien medida "
            "y si tiene largo suficiente.")
    elif not (niv_der and niv_izq):
        q["cofecha"] = None
        lado = "el tramo reciente" if niv_der else "el tramo antiguo"
        partes.append(
            f"Solo {lado} alcanza significancia, así que el resultado es "
            "indicativo: sirve para orientar la revisión, no para dar por "
            "fechada la serie.")
    else:
        q["cofecha"] = True
        if q["nivel"] < 99:
            partes.append(
                f"Los dos tramos son significativos, el más débil al "
                f"{q['nivel']} %.")

    # ── Veredicto ──────────────────────────────────────────────────────
    # La búsqueda siempre encuentra ALGUNA partición, también en una serie
    # bien fechada, y el informe la presentaba como un error a corregir
    # («hay que INSERTAR 10 anillos») aunque el mismo texto acabara de decir
    # que la mejora no superaba el umbral, o aunque la corrección dejara el
    # tramo con MENOS correlación. Ahora el texto depende de un veredicto:
    #   sin_quiebre  corregir no mejora: la ganancia no es positiva o el tramo
    #                que habría que mover empeora.
    #   compatible   mejora, pero no más que lo que la misma búsqueda gana en
    #                las series ya fechadas del sitio: no hay evidencia de error.
    #   quiebre      la alarma combinada salta (ganancia o segmentos, ver
    #                `nulo_sin_fuga`) y la partición mejora la serie.
    #   segmentos    la alarma salta por los segmentos, pero ninguna partición
    #                única corrige la serie: desfase de toda la serie o dos
    #                errores que se compensan.
    #   sin_nulo     no hay colección con qué comparar: el resultado es
    #                indicativo y el texto lo advierte.
    # Solo cambia lo que se dice. La zona y las candidatas son las mismas, así
    # que lo validado no se mueve.
    _tramo_mov = q["tramos"][0] if len(q["tramos"]) > 1 else None
    _mejora_tramo = bool(_tramo_mov is not None and np.isfinite(_tramo_mov["r"])
                         and np.isfinite(_tramo_mov["r_sin_corregir"])
                         and _tramo_mov["r"] > _tramo_mov["r_sin_corregir"])
    _gana = bool(np.isfinite(q.get("ganancia", np.nan)) and q["ganancia"] > 0)
    _con_nulo = bool(q.get("nulo") == "coleccion" and np.isfinite(
        q.get("umbral_p", np.nan) if q.get("nulo_metodo") == "sin_fuga"
        else q.get("umbral_nulo", np.nan)))
    if not (_gana and _mejora_tramo):
        q["veredicto"] = ("segmentos" if _con_nulo and q.get("alarma_segmentos")
                          else "sin_quiebre")
    elif _con_nulo:
        q["veredicto"] = "quiebre" if q.get("confiable") else "compatible"
    else:
        q["veredicto"] = "sin_nulo"

    # Advertencia permanente sobre el nivel nominal.
    #
    # Los porcentajes de arriba son los de una correlación calculada UNA vez.
    # Acá se eligió la mejor de miles de particiones, así que están inflados y
    # hay que leerlos como descripción del tramo, no como prueba.
    #
    # Se probó calibrarlos con un nulo —la misma búsqueda contra la cronología
    # rotada— y NO sirve como veredicto: rotar destruye la señal, la base cae
    # a cero y cualquier partición gana mucho, de modo que el umbral queda tan
    # alto que rechaza series que sí cofechan. Verificado con COS300A a la que
    # se le borró el anillo de 1950: los dos tramos al 99 %, la corrección
    # correcta, y el nulo igual la rechazaba. Un nulo bien puesto tendría que
    # conservar la correlación de base y variar solo el quiebre; queda
    # pendiente construirlo.
    _f2 = (lambda v: f"{v:.2f}" if np.isfinite(v) else "—")
    _sin_fuga = q.get("nulo_metodo") == "sin_fuga"
    _peor = (q.get("segmentos") or {}).get("peor")
    _L_seg = (q.get("segmentos") or {}).get("largo_segmento")

    def _txt_segmento():
        return (f"el segmento {_peor['anio_ini']}–{_peor['anio_fin']} "
                f"correlaciona mejor desplazado {_peor['mejor_desfase']:+d} "
                f"año(s) (r = {_peor['mejor_r']:.2f}, contra {_peor['r']:.2f} "
                f"como está fechado)")

    if q["veredicto"] == "segmentos":
        partes.append(
            f"Ninguna partición única mejora la serie, pero {_txt_segmento()}. "
            f"Con segmentos de {_L_seg} años eso no pasa con esa fuerza en "
            f"las {q.get('n_nulo_series', 0)} series fechadas de la colección "
            f"(es la bandera B de COFECHA): hay un problema de fechado que la "
            f"partición no ubica. Puede ser un desfase de toda la serie o dos "
            f"errores que se compensan; conviene revisar ese segmento con el "
            f"skeleton o la madera.")
        q["accion"] = None
        q["rango_error"] = (int(_peor["anio_ini"]), int(_peor["anio_fin"]))
        q["texto"] = " ".join(partes)
        return q
    if q["veredicto"] == "sin_quiebre":
        if not _gana:
            partes.append(
                f"Corregir no mejora la serie: la mejor partición la deja con "
                f"r = {q['r']:.2f}, y sin corregir tiene {q['r_sin_quiebre']:.2f}.")
        else:
            partes.append(
                "Corregir no mejora la serie: el tramo que habría que mover "
                "queda con menos correlación que sin moverlo.")
        partes.append("No hay un quiebre de fechado que corregir.")
        q["accion"] = None
        q["rango_error"] = (int(a0), int(a1))
        q["texto"] = " ".join(partes)
        return q
    if q["veredicto"] == "compatible":
        _como = (", cada una contra la cronología sin su árbol, y ningún "
                 "segmento calza mejor desplazado más de lo que se ve en "
                 "ellas" if _sin_fuga else "")
        partes.append(
            f"La mejor corrección ganaría {q['ganancia']:.2f} en la correlación "
            f"de la serie, pero las otras {q.get('n_nulo_series', 0)} series ya "
            f"fechadas del sitio ganan hasta {_f2(q['umbral_nulo'])} con la misma "
            f"búsqueda{_como}: la serie es compatible con estar bien fechada, y no "
            f"conviene corregirla sin otra evidencia, como el skeleton o la "
            f"madera. Si igual quieres revisarla, la mejor partición pone el "
            f"posible error entre {a0} y {a1}"
            + (f" (años para mirar primero, {criterio_txt}: {anios_txt})."
               if anios_txt else "."))
        q["accion"] = None
        q["rango_error"] = (int(a0), int(a1))
        q["texto"] = " ".join(partes)
        return q

    if q.get("cofecha") is not False:
        if q.get("nulo") == "coleccion" and np.isfinite(q.get("umbral_nulo", np.nan)):
            if q.get("confiable") and _sin_fuga and not q.get("alarma_ganancia"):
                partes.append(
                    f"La mejora ({q['ganancia']:.2f}) por sí sola no supera lo "
                    f"que esta búsqueda consigue en las otras "
                    f"{q.get('n_nulo_series', 0)} series fechadas de la "
                    f"colección (umbral {_f2(q['umbral_nulo'])}), pero "
                    f"{_txt_segmento()}, más de lo que pasa en ellas con "
                    f"segmentos de {_L_seg} años (la bandera B de COFECHA): hay "
                    f"un error de fechado.")
            elif q.get("confiable"):
                partes.append(
                    f"La mejora ({q['ganancia']:.2f}) SUPERA lo que esta misma "
                    f"búsqueda consigue en las otras {q.get('n_nulo_series', 0)} "
                    f"series de la colección, que están fechadas"
                    + (", cada una contra la cronología sin su árbol"
                       if _sin_fuga else "")
                    + f" (umbral {_f2(q['umbral_nulo'])}): el quiebre no se "
                    f"explica por la libertad del método.")
                if _sin_fuga and q.get("alarma_segmentos") and _peor:
                    partes.append(f"Lo confirman los segmentos: {_txt_segmento()}.")
            else:
                partes.append(
                    f"ATENCIÓN: la mejora ({q['ganancia']:.2f}) NO supera lo que "
                    f"esta búsqueda consigue en las otras "
                    f"{q.get('n_nulo_series', 0)} series ya fechadas de la "
                    f"colección (umbral {_f2(q['umbral_nulo'])}). El año de "
                    f"abajo es el mejor candidato, pero podría no haber ningún "
                    f"error que corregir.")
        else:
            partes.append(
                "Los niveles de confianza describen cada tramo, no prueban el "
                "quiebre: la búsqueda probó miles de posiciones y se quedó con "
                "la mejor, así que están algo inflados.")
    q["rango_error"] = (int(a0), int(a1))
    partes.append(f"Probablemente {signo} {cuantos} anillo(s) entre {a0} y "
                  f"{a1}: {accion} en uno de esos años.")
    # ¿Puede haber un error mayor que «Máx corr»? Se avisa sin proponer más
    # anillos que el máximo, y solo si el veredicto ya señala un error. Dos
    # señales: la corrección llega al máximo, o el localizador solo (sin nulo,
    # es rápido) buscando hasta ±10 pide más anillos y calza claramente mejor.
    # En las seis cronologías (Validacion/maximo_localizador/error_mayor.py)
    # el aviso sale en el 2 % de las series sanas, el 4-6 % de las que tienen
    # un error, el 38-40 % de las que tienen 2 o 3 (casi siempre porque son 3)
    # y el 67-70 % de las que tienen 4 a 6.
    _md = int(kwargs.get("max_desfase", MAX_DESFASE_DEFECTO))
    q["error_mayor"] = None
    if q.get("veredicto") in ("quiebre", "segmentos") and _md < BUSQUEDA_AMPLIA:
        try:
            amplia = localizar_quiebre(serie_std, crono_std,
                                       **{**kwargs, "max_desfase": BUSQUEDA_AMPLIA})
        except Exception:
            amplia = {}
        k = abs(int(amplia.get("delta") or 0))
        mejora = (amplia.get("ganancia", np.nan) or np.nan) - q.get("ganancia", np.nan)
        if k > _md and np.isfinite(mejora) and mejora > MARGEN_ERROR_MAYOR:
            q["error_mayor"] = k
            partes.append(
                f"Buscando hasta ±{BUSQUEDA_AMPLIA}, la serie calza mejor con "
                f"{k} anillos de diferencia (r {_f2(amplia.get('r'))} frente a "
                f"{_f2(q.get('r'))}): puede haber un error mayor que Máx corr "
                f"({_md}), o varios. Sube Máx corr a {k} y vuelve a co-datar.")
        elif cuantos >= _md:
            partes.append(
                f"Es el máximo que se buscó (Máx corr = {_md}): si el error "
                f"puede ser mayor, súbelo y vuelve a co-datar.")
    if anios_txt:
        partes.append(f"Años para revisar, {criterio_txt}: {anios_txt}.")
    q["texto"] = " ".join(partes)
    return q


def _fase_aleatoria(x: np.ndarray, rng) -> np.ndarray:
    """Sustituta con el MISMO espectro de potencia y fases al azar.

    Conserva exactamente la autocorrelación de la serie —a cualquier orden, no
    solo el primero— pero destruye la estructura temporal. Es el sustituto
    estándar para este tipo de contraste.

    Hace falta porque un ruido AR(1) es demasiado simple: las series reales
    tienen persistencia de orden mayor y variabilidad decadal que la búsqueda
    puede aprovechar, así que un nulo AR(1) subestima lo que se consigue por
    azar y deja pasar falsos positivos.
    """
    n = len(x)
    F = np.fft.rfft(x - x.mean())
    fases = rng.uniform(0, 2 * np.pi, len(F))
    fases[0] = 0.0
    if n % 2 == 0:
        fases[-1] = 0.0
    G = np.abs(F) * np.exp(1j * fases)
    out = np.fft.irfft(G, n=n)
    sd = out.std()
    return out / sd if sd > 0 else out


def _ruido_ar1(n: int, phi: float, rng) -> np.ndarray:
    """Ruido con autocorrelación de primer orden `phi`, varianza 1."""
    phi = float(np.clip(phi, -0.95, 0.95))
    e = rng.standard_normal(n)
    out = np.empty(n)
    out[0] = e[0] / np.sqrt(max(1.0 - phi * phi, 1e-6))
    for t in range(1, n):
        out[t] = phi * out[t - 1] + e[t]
    s = out.std()
    return out / s if s > 0 else out


def evaluar_con_sustitutas(serie_std: pd.Series, crono_std: pd.Series,
                            n_nulo: int = 60, percentil: float = 95.0,
                            semilla: int = 0, **kwargs) -> dict:
    """Decide si el quiebre es real, comparándolo con series SIN error.

    POR QUÉ NO SIRVE ROTAR LA CRONOLOGÍA
    ------------------------------------
    El primer nulo que probamos corría la misma búsqueda contra la cronología
    rotada. Eliminaba los falsos positivos, pero rechazaba también los casos
    verdaderos, y la razón es de fondo: rotar destruye la señal, así que la
    correlación de base cae a cero y CUALQUIER partición gana mucho. Para una
    serie que sí cofecha, la base ya es alta y arreglar un anillo gana poco,
    aunque el resultado sea excelente. Las dos ganancias no son comparables.

    LA PREGUNTA CORRECTA
    --------------------
    No es «¿cuánto gana la búsqueda cuando no hay ninguna señal?» sino
    «¿cuánto gana cuando hay señal pero NO hay error de datación?».

    Para responderla se generan series SUSTITUTAS que conservan lo que
    importa y no tienen quiebre:

      · la misma correlación con la cronología que alcanza la serie una vez
        corregida — o sea el nivel al que aspira la corrección propuesta;
      · la misma persistencia, mediante ruido autorregresivo ajustado a la
        autocorrelación de la serie real;
      · el mismo largo y los mismos años, para que el espacio de búsqueda
        tenga exactamente el mismo tamaño.

    Sobre cada sustituta se corre la misma búsqueda y se anota su ganancia.
    Si la ganancia real supera el percentil de esa distribución, el quiebre no
    se explica por la libertad del método.

    Devuelve el diccionario de `localizar_quiebre` más `umbral_nulo`,
    `ganancia_nula`, `p_valor` y `confiable`.
    """
    q = localizar_quiebre(serie_std, crono_std, **kwargs)
    q["umbral_nulo"] = float("nan")
    q["ganancia_nula"] = float("nan")
    q["p_valor"] = float("nan")
    q["nulo"] = "sustitutas"
    if q.get("anio") is None or not np.isfinite(q.get("ganancia", np.nan)):
        q["confiable"] = False
        return q

    s = pd.to_numeric(serie_std, errors="coerce").dropna().sort_index()
    c = pd.to_numeric(crono_std, errors="coerce").dropna().sort_index()
    com = s.index.intersection(c.index)
    if len(com) < 40:
        q["confiable"] = False
        return q

    # Nivel de correlación al que aspira la corrección: el de la serie ya
    # partida. Es lo que la sustituta debe reproducir SIN quiebre.
    r_obj = float(np.clip(q["r"], -0.95, 0.95))
    x = s.to_numpy(dtype=float)
    phi = 0.0
    if len(x) > 5 and np.std(x) > 0:
        z = x - x.mean()
        phi = float(np.corrcoef(z[:-1], z[1:])[0, 1])
        if not np.isfinite(phi):
            phi = 0.0

    cz = c.reindex(s.index)
    hay = cz.notna().to_numpy()
    base = cz.to_numpy(dtype=float)
    if hay.sum() < 40:
        q["confiable"] = False
        return q
    m = np.nanmean(base[hay])
    sd = np.nanstd(base[hay])
    if sd <= 0:
        q["confiable"] = False
        return q
    base_z = np.where(hay, (base - m) / sd, 0.0)

    # Residuo real de la serie respecto de la cronología: es lo que se
    # aleatoriza, para que la sustituta herede su espectro completo.
    beta = r_obj * (np.std(x) / 1.0) if np.std(x) > 0 else 0.0
    resid = (x - x.mean()) / (np.std(x) or 1.0) - r_obj * base_z

    rng = np.random.default_rng(semilla)
    ganancias = []
    for _ in range(int(n_nulo)):
        e = _fase_aleatoria(resid, rng)
        sint = r_obj * base_z + np.sqrt(max(1.0 - r_obj * r_obj, 0.0)) * e
        # Donde la cronología no cubre, la sustituta es solo ruido: igual que
        # la serie real, que ahí tampoco tiene con qué correlacionar.
        sint = np.where(hay, sint, e)
        qn = localizar_quiebre(pd.Series(sint, index=s.index), c, **kwargs)
        g = qn.get("ganancia", np.nan)
        if np.isfinite(g):
            ganancias.append(float(g))

    if len(ganancias) < 15:
        q["confiable"] = False
        return q
    g = np.asarray(ganancias)
    q["umbral_nulo"] = float(np.percentile(g, percentil))
    q["ganancia_nula"] = float(g.mean())
    q["p_valor"] = float((g >= q["ganancia"]).mean())
    q["confiable"] = bool(q["ganancia"] > q["umbral_nulo"])
    return q


def nulo_de_coleccion(series_std: dict, crono_std, excluir: str | None = None,
                       percentil: float = 95.0, **kwargs) -> dict:
    """Umbral de ganancia a partir de las OTRAS series de la colección.

    DESDE LA 2.6.0 EL INFORME USA `nulo_sin_fuga`. Esta función compara las
    series de la colección con la MISMA cronología, que en el uso normal las
    contiene, y por eso deja pasar más falsos positivos (22 % en el benchmark
    de 2026). Se conserva para poder reproducir las cifras anteriores.

    ES EL NULO QUE FUNCIONA, y conviene entender por qué después de dos que
    no funcionaron.

    El primero rotaba la cronología. Eliminaba los falsos positivos pero
    rechazaba los casos verdaderos: rotar destruye la señal, la correlación de
    base cae a cero y cualquier partición gana mucho, así que el umbral queda
    altísimo.

    El segundo generaba series sustitutas con la misma correlación y el mismo
    espectro. Detectaba todo, pero dejaba pasar hasta un 39 % de falsos
    positivos: ninguna sustituta sintética reproduce la complejidad de una
    serie real —persistencia de orden alto, relación no estacionaria con la
    cronología, perturbaciones locales— y la búsqueda explota justamente eso.

    La salida es no inventar el nulo sino MEDIRLO: correr la misma búsqueda
    sobre las demás series de la colección, que están fechadas, y quedarse con
    el percentil de sus ganancias. Ese umbral incorpora toda la complejidad
    real porque proviene de datos reales, y responde exactamente la pregunta
    que importa: cuánto gana esta búsqueda en una serie de este sitio, de esta
    especie, con esta cronología, cuando NO hay error de datación.

    Medido sobre las cuatro especies, con un anillo borrado en un año conocido:

                    falsos+   detecta
        roble          6 %     100 %
        ciprés         6 %     100 %
        araucaria      0 %     100 %
        lenga         11 %      78 %

    Requiere al menos ocho series además de la evaluada. Con menos, el
    percentil no es estable y conviene `evaluar_con_sustitutas`, aceptando su
    tasa de falsos positivos más alta.

    Devuelve {"umbral", "ganancias", "n"}.
    """
    gan = []
    for nombre, serie in series_std.items():
        if excluir is not None and nombre == excluir:
            continue
        try:
            q = localizar_quiebre(serie, crono_std, **kwargs)
        except Exception:
            continue
        g = q.get("ganancia", np.nan)
        if np.isfinite(g):
            gan.append(float(g))
    if len(gan) < 8:
        return {"umbral": float("nan"), "ganancias": gan, "n": len(gan)}
    return {"umbral": float(np.percentile(gan, percentil)),
            "ganancias": gan, "n": len(gan)}


# ─────────────────────────────────────────────────────────────────────────
# Nulo sin fuga y alarma por segmentos (2.6.0)
# ─────────────────────────────────────────────────────────────────────────
#
# LA FUGA DEL NULO DE COLECCIÓN
# `nulo_de_coleccion` mide cuánto gana la búsqueda en las otras series del
# sitio, pero contra la MISMA cronología de referencia. En el uso normal esas
# series son las que forman la cronología: cada una se compara con un
# promedio que la contiene, su correlación sale inflada y su ganancia
# achicada. El umbral queda bajo y deja pasar series bien fechadas. Medido en
# el benchmark de 2026 (2454 casos de las seis cronologías, COFECHA 4.04P y
# xDateR como referencia), el 22 % de las series intactas salía «quiebre».
#
# `nulo_sin_fuga` compara cada serie de la colección con una cronología
# armada SIN su árbol, que es la situación de la serie que se evalúa. Para
# que no cueste una reconstrucción por serie, las series se alinean una sola
# vez y para cada una se recalcula solo la media biponderada de las otras
# (`_biweight_filas`). Da el mismo umbral que reconstruir la cronología
# completa (diferencias de 1e-14) y tarda lo mismo que el nulo anterior.
#
# LA ALARMA POR SEGMENTOS
# COFECHA no busca una partición: mira segmento por segmento si la serie
# calza mejor corrida unos años (bandera B). Con segmentos largos detecta
# casi todo; con segmentos cortos marca también series sanas (63 % en CMZ6,
# 60 % en LRL). El localizador y los segmentos aciertan en casos distintos,
# así que el veredicto usa los dos: cada señal se convierte en un p-valor
# contra la colección (la proporción de series fechadas que llegan a ese
# valor) y la alarma salta si el MENOR de los dos es más chico que lo que se
# observa en las propias series fechadas en el percentil pedido. Así la tasa
# de falsas alarmas queda en el nivel nominal sin ajustar ninguna constante
# a mano: nada se calibró con las seis cronologías del benchmark.
#
# Medido en el benchmark, al 5 %:
#                         detecta   falsas alarmas
#   COFECHA 4.04P (B)       94 %        15 %
#   DPI 2.6.0 anterior      87 %        22 %
#   DPI, ganancia sin fuga  79 %         6 %
#   DPI, las dos señales    90 %         6 %
# Con la MISMA tasa de falsas alarmas (5 %) COFECHA detecta el 89 %.

def _biweight_filas(M: np.ndarray, c: float = 9.0, minimo: int = 6) -> np.ndarray:
    """Media biponderada de cada fila de M (años × series), ignorando NaN.

    Es `_biweight_mean` de la construcción de cronologías aplicada a todas
    las filas a la vez: c = 9, mediana si hay menos de `minimo` valores o si
    la MAD es cero. Las medianas salen de ordenar cada fila, que es mucho más
    rápido que `np.nanmedian` y da el mismo valor.
    """
    M = np.asarray(M, dtype=float)
    ok = np.isfinite(M)
    n = ok.sum(axis=1)

    def _mediana(S, n):
        i = np.clip((n - 1) // 2, 0, None)
        j = np.clip(n // 2, 0, None)
        a = np.take_along_axis(S, i[:, None], 1)[:, 0]
        b = np.take_along_axis(S, j[:, None], 1)[:, 0]
        with np.errstate(invalid="ignore"):
            return np.where(n > 0, (a + b) / 2, np.nan)

    if M.shape[1] == 0:
        return np.full(M.shape[0], np.nan)
    m = _mediana(np.sort(np.where(ok, M, np.inf), axis=1), n)
    with np.errstate(invalid="ignore"):
        dev = np.where(ok, np.abs(M - m[:, None]), np.inf)
    mad = _mediana(np.sort(dev, axis=1), n)
    with np.errstate(invalid="ignore", divide="ignore"):
        u = (M - m[:, None]) / (c * mad[:, None] + 1e-6)
        w = np.where(ok & (np.abs(u) <= 1), (1 - u ** 2) ** 2, 0.0)
        sw = w.sum(axis=1)
        bw = (w * np.where(ok, M, 0.0)).sum(axis=1) / np.where(sw > 0, sw, 1.0)
    out = np.where((n < minimo) | ~(mad > 0) | ~(sw > 0), m, bw)
    return np.where(n == 0, np.nan, out)


def _preblanquear(s: pd.Series) -> pd.Series:
    """Residuos AR (orden por AIC, como COFECHA). Si falla, la serie tal cual.

    Los segmentos se comparan sin la persistencia de cada serie: con ella, la
    correlación a un año de desfase hereda parte de la fechada y un segmento
    débil cambia de «mejor desfase» por azar. Medido en el benchmark, la
    alarma por segmentos detecta 89 % preblanqueada y 82 % sin preblanquear,
    con la misma tasa de falsas alarmas.
    """
    try:
        from modulo_codatacion import _residualizar_indice
        r = _residualizar_indice(s, max_orden=3)
        return r if r is not None and not r.empty else s
    except Exception:
        return s


def segmentos_cofecha(serie_std: pd.Series, crono_std: pd.Series,
                      largo_segmento: int = 50, avance: int | None = None,
                      max_desfase: int = MAX_DESFASE_DEFECTO, preblanquear: bool = True) -> dict:
    """Segmentos de la serie contra la cronología, a la manera de COFECHA.

    Segmentos de `largo_segmento` años que avanzan de a `avance` (la mitad,
    si no se da) sobre la grilla de años divisibles por el avance; el primero
    y el último se corren hasta el borde de la serie con el largo completo
    (`_nuc.tramos_de_serie`). En cada uno se compara la correlación fechada
    con la de los desfases de −`max_desfase` a +`max_desfase`.

    Devuelve {"segmentos", "puntaje", "peor", "largo_segmento", "avance"}.
    `puntaje` es la mayor ventaja de un desfase sobre el fechado en algún
    segmento (r del mejor desfase − r fechada); es positivo justo cuando
    COFECHA pondría una B. `peor` es ese segmento.
    """
    L = int(largo_segmento)
    av = int(avance) if avance else max(L // 2, 1)
    vacio = {"segmentos": [], "puntaje": float("nan"), "peor": None,
             "largo_segmento": L, "avance": av}
    x = pd.to_numeric(serie_std, errors="coerce").dropna().sort_index()
    y = pd.to_numeric(crono_std, errors="coerce").dropna().sort_index()
    if x.size < 10 or y.size < 10:
        return vacio
    if preblanquear:
        x, y = _preblanquear(x), _preblanquear(y)
    al = _alinear(x, y)
    if al is None:
        return vacio
    anios, xv, yv = al
    acum = _acumulados_por_desfase(xv, yv, max_desfase)
    hay = np.isfinite(xv)
    pos = np.flatnonzero(hay)
    a0, a1 = int(anios[pos[0]]), int(anios[pos[-1]])
    ini = (a0 // av) * av
    grilla = []
    while ini <= a1:
        grilla.append((ini, ini + L - 1))
        ini += av
    minimo = av + 1
    segs = []
    for g0, g1, a, b in _nuc.tramos_de_serie(anios, hay, grilla, L, minimo,
                                             borde=hay & np.isfinite(yv)):
        r0, n0 = acum[0].r(a, b)
        if not np.isfinite(r0):
            continue
        rs = {}
        for k in range(-max_desfase, max_desfase + 1):
            if k == 0:
                continue
            rk, nk = acum[k].r(a, b)
            if np.isfinite(rk) and nk >= minimo:
                rs[k] = rk
        if not rs:
            continue
        k_m = max(rs, key=lambda k: rs[k])
        segs.append({"inicio": int(g0), "fin": int(g1),
                     "anio_ini": int(anios[a]), "anio_fin": int(anios[b - 1]),
                     "r": float(r0), "n": int(n0),
                     "mejor_desfase": int(k_m), "mejor_r": float(rs[k_m]),
                     "ventaja": float(rs[k_m] - r0),
                     "bandera": "B" if rs[k_m] > r0 else ""})
    if not segs:
        return vacio
    peor = max(segs, key=lambda s: s["ventaja"])
    return {"segmentos": segs, "puntaje": peor["ventaja"], "peor": peor,
            "largo_segmento": L, "avance": av}


def _p_valor(pool: np.ndarray, v: float) -> float:
    """Proporción de la colección que llega a `v` (con la serie evaluada)."""
    if not np.isfinite(v):
        return 1.0
    return float((np.sum(pool >= v) + 1) / (pool.size + 1))


def _umbral_para_p(pool: np.ndarray, umbral_p: float) -> float:
    """Menor valor que, solo, ya dispara la alarma (para el texto)."""
    if pool.size == 0 or not np.isfinite(umbral_p):
        return float("nan")
    for v in np.sort(np.unique(pool[np.isfinite(pool)])):
        if _p_valor(pool, np.nextafter(v, np.inf)) < umbral_p:
            return float(v)
    return float("inf")


_CACHE_NULO: dict = {}


def nulo_sin_fuga(series_std: dict, arboles: dict | None = None,
                  excluir: str | None = None, percentil: float = 95.0,
                  largo_segmento: int = 50, avance: int | None = None,
                  max_desfase: int = MAX_DESFASE_DEFECTO, min_tramo: int | None = None,
                  indices: dict | None = None) -> dict:
    """Nulo de colección sin fuga: cada serie contra la cronología sin su árbol.

    `series_std` son las series fechadas, ya transformadas igual que la que
    se evalúa; `arboles` da el árbol de cada una ({nombre: árbol}, ver
    `agrupar_por_arbol`). Sin él, cada serie es su propio árbol. La serie
    `excluir` no entra ni al nulo ni a las cronologías.

    `indices`, si se da, son las mismas series estandarizadas como la
    cronología de referencia, y con ellas se arman las cronologías sin cada
    árbol; si no, se usan `series_std`. Hace falta cuando la serie se compara
    cruda contra una cronología de índices (el modo por omisión del panel):
    el promedio de anchos crudos no es una cronología, y la ganancia de una
    serie cruda contra él no se parece a la de la serie evaluada contra la
    referencia.

    Para cada serie se miden las dos señales que usa el veredicto: la
    ganancia del localizador y el puntaje de segmentos. Devuelve
      umbral          ganancia que, sola, dispara la alarma
      umbral_segmentos  ídem para el puntaje de segmentos
      umbral_p        p-valor combinado que dispara la alarma (ver arriba)
      ganancias, puntajes, n, n_arboles, largo_segmento, avance, metodo
    Con menos de nueve series útiles, `umbral` es NaN y el informe recurre a
    los nulos de reserva, como antes.

    El resultado se guarda en memoria: co-datar de nuevo con la misma
    colección no lo vuelve a calcular.
    """
    nombres = [n for n in series_std if n != excluir]
    clave = (tuple((n, int(series_std[n].size),
                    float(pd.to_numeric(series_std[n], errors="coerce").sum()),
                    str((arboles or {}).get(n, n)),
                    float(pd.to_numeric((indices or {}).get(n, pd.Series(dtype=float)),
                                        errors="coerce").sum()))
                   for n in nombres),
             float(percentil), int(largo_segmento), avance, int(max_desfase),
             min_tramo)
    if clave in _CACHE_NULO:
        return _CACHE_NULO[clave]

    series = {}
    for n in nombres:
        s = pd.to_numeric(series_std[n], errors="coerce").dropna()
        if s.size > 0:
            series[n] = s.sort_index()
    nombres = list(series)
    if not nombres:
        return {"umbral": float("nan"), "ganancias": [], "n": 0}
    y0 = min(int(s.index.min()) for s in series.values())
    y1 = max(int(s.index.max()) for s in series.values())
    anios = np.arange(y0, y1 + 1, dtype=np.int64)
    M = np.full((anios.size, len(nombres)), np.nan)
    for j, n in enumerate(nombres):
        s = series[n]
        if indices is not None and n in indices:
            s = pd.to_numeric(indices[n], errors="coerce").dropna()
            s = s[(s.index >= y0) & (s.index <= y1)]
        M[np.asarray(s.index, dtype=np.int64) - y0, j] = s.to_numpy(dtype=float)
    arbol = np.array([str((arboles or {}).get(n, n)) for n in nombres])

    gan, pun = [], []
    for j, n in enumerate(nombres):
        s = series[n]
        otras = arbol != arbol[j]
        if not otras.any():
            gan.append(np.nan); pun.append(np.nan)
            continue
        lo = int(s.index.min()) - y0 - max_desfase - 1
        hi = int(s.index.max()) - y0 + max_desfase + 2
        lo, hi = max(lo, 0), min(hi, anios.size)
        cro = pd.Series(_biweight_filas(M[lo:hi][:, otras]),
                        index=anios[lo:hi]).dropna()
        try:
            g = localizar_quiebre(s, cro, max_desfase=max_desfase,
                                  min_tramo=min_tramo).get("ganancia", np.nan)
        except Exception:
            g = np.nan
        try:
            p = segmentos_cofecha(s, cro, largo_segmento, avance,
                                  max_desfase)["puntaje"]
        except Exception:
            p = np.nan
        gan.append(g if np.isfinite(g) else np.nan)
        pun.append(p if np.isfinite(p) else np.nan)
    gan = np.asarray(gan, dtype=float)
    pun = np.asarray(pun, dtype=float)
    utiles = np.isfinite(gan)
    out = {"ganancias": [float(v) for v in gan[utiles]],
           "puntajes": [float(v) for v in pun[np.isfinite(pun)]],
           "n": int(utiles.sum()), "n_arboles": int(np.unique(arbol).size),
           "largo_segmento": int(largo_segmento),
           "avance": int(avance) if avance else max(int(largo_segmento) // 2, 1),
           "metodo": "sin_fuga", "umbral": float("nan"),
           "umbral_segmentos": float("nan"), "umbral_p": float("nan")}
    if utiles.sum() < 8:
        return out
    # Cada serie del nulo con su p combinado, contra las DEMÁS (sin ella).
    g_ = np.where(np.isfinite(gan), gan, -np.inf)
    p_ = np.where(np.isfinite(pun), pun, -np.inf)
    n_ = g_.size
    pm = []
    for i in range(n_):
        pg = (np.sum(np.delete(g_, i) >= g_[i]) + 1) / n_ if np.isfinite(gan[i]) else 1.0
        ps = (np.sum(np.delete(p_, i) >= p_[i]) + 1) / n_ if np.isfinite(pun[i]) else 1.0
        pm.append(min(pg, ps))
    umbral_p = float(np.percentile(pm, 100.0 - percentil))
    out["umbral_p"] = umbral_p
    out["_g"] = g_
    out["_p"] = p_
    out["umbral"] = _umbral_para_p(g_, umbral_p)
    out["umbral_segmentos"] = _umbral_para_p(p_, umbral_p)
    if len(_CACHE_NULO) > 16:
        _CACHE_NULO.clear()
    _CACHE_NULO[clave] = out
    return out


def evaluar_con_coleccion(serie_std: pd.Series, crono_std: pd.Series,
                           series_std: dict, excluir: str | None = None,
                           percentil: float = 95.0, nulo: dict | None = None,
                           arboles: dict | None = None,
                           largo_segmento: int = 50,
                           indices: dict | None = None,
                           **kwargs) -> dict:
    """Localiza el quiebre y lo contrasta con el nulo de la colección.

    Desde la 2.6.0 el nulo es `nulo_sin_fuga` y la decisión usa dos señales,
    la ganancia del localizador y los segmentos tipo COFECHA (ver el
    comentario de arriba). `confiable` es la alarma combinada; además quedan
    `alarma_ganancia`, `alarma_segmentos` y el detalle `segmentos`.

    `nulo` permite pasar el resultado de `nulo_sin_fuga` ya calculado,
    para no repetir la búsqueda sobre toda la colección en cada quiebre de
    una cascada.
    """
    q = localizar_quiebre(serie_std, crono_std, **kwargs)
    md = kwargs.get("max_desfase", MAX_DESFASE_DEFECTO)
    if nulo is None:
        nulo = nulo_sin_fuga(series_std, arboles=arboles, excluir=excluir,
                             percentil=percentil, largo_segmento=largo_segmento,
                             max_desfase=md, min_tramo=kwargs.get("min_tramo"),
                             indices=indices)
    q["umbral_nulo"] = nulo["umbral"]
    q["n_nulo_series"] = nulo["n"]
    q["nulo"] = "coleccion"
    q["nulo_metodo"] = nulo.get("metodo", "con_fuga")
    if nulo["ganancias"]:
        g = np.asarray(nulo["ganancias"])
        q["ganancia_nula"] = float(g.mean())
        q["p_valor"] = float((g >= q.get("ganancia", -np.inf)).mean())
    if nulo.get("metodo") != "sin_fuga":
        # Nulo de la 2.5.0 (pasado a mano): solo la ganancia.
        q["confiable"] = bool(np.isfinite(nulo["umbral"])
                              and np.isfinite(q.get("ganancia", np.nan))
                              and q["ganancia"] > nulo["umbral"])
        return q
    seg = segmentos_cofecha(serie_std, crono_std,
                            nulo.get("largo_segmento", largo_segmento),
                            nulo.get("avance"), md)
    q["segmentos"] = seg
    q["umbral_segmentos"] = nulo.get("umbral_segmentos", float("nan"))
    up = nulo.get("umbral_p", float("nan"))
    q["umbral_p"] = up
    ok = np.isfinite(up)
    g = q.get("ganancia", np.nan)
    pg = _p_valor(nulo["_g"], g if np.isfinite(g) and g > 0 else np.nan) if ok else 1.0
    ps = _p_valor(nulo["_p"], seg["puntaje"]) if ok else 1.0
    q["p_ganancia"], q["p_segmentos"] = pg, ps
    q["alarma_ganancia"] = bool(ok and pg < up)
    q["alarma_segmentos"] = bool(ok and ps < up)
    q["confiable"] = q["alarma_ganancia"] or q["alarma_segmentos"]
    return q
