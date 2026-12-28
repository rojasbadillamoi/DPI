"""
modulo_envio.py — Pasar una medición a Co-Datación o a COFECHA sin guardarla.

La pestaña de medición arma un `Envio` por radio y la pestaña de destino decide
con `resolver` dónde va cada uno: la serie que llega por primera vez se suma, y
la que ya se había enviado se actualiza en su lugar, aunque el radio haya
cambiado de nombre al terminarlo. Solo se pregunta cuando se podría perder algo:
una corrección hecha en Co-Datación, o una serie de un archivo que se llama
igual.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from PyQt6.QtWidgets import QMessageBox

# Un archivo Tucson guarda milésimas de mm. La serie enviada va igual, para que
# las correlaciones sean las mismas que después de guardarla y volver a abrirla.
_POR_MM = 1000


@dataclass(frozen=True)
class Envio:
    """Un radio tal como estaba al enviarlo."""
    clave: str         # identifica al radio aunque cambie de nombre
    nombre: str
    imagen: str        # ruta de la imagen
    serie: pd.Series   # ancho en mm por año

    @property
    def archivo(self) -> str:
        return os.path.basename(self.imagen)

    def tabla(self) -> pd.DataFrame:
        """Como guarda las series el panel de Co-Datación."""
        return pd.DataFrame({"Ancho_mm": self.serie.to_numpy(copy=True)},
                            index=pd.Index(self.serie.index, name="Anio"))


@dataclass(frozen=True)
class Paso:
    """Qué hacer con un envío en el destino."""
    envio: Envio
    nombre: str            # con el que queda
    previa: str | None     # nombre que tenía y que hay que sacar
    cambia: bool           # False: ya está ahí y no hay que tocarla


def serie_de_mediciones(datos: list[dict]) -> pd.Series:
    """De la lista {anio, ancho_mm} de un radio a una serie por año, en orden."""
    datos = sorted(datos, key=lambda d: d["anio"])
    return pd.Series(
        [round(float(d["ancho_mm"]) * _POR_MM) / _POR_MM for d in datos],
        index=pd.Index([int(d["anio"]) for d in datos], name="Anio", dtype="int64"),
        dtype=float)


def ancho_de(tabla) -> pd.Series:
    """La serie de anchos de una tabla de Co-Datación (o ella misma)."""
    s = tabla["Ancho_mm"] if isinstance(tabla, pd.DataFrame) else tabla
    return pd.to_numeric(s, errors="coerce").dropna()


def iguales(a, b) -> bool:
    """Mismos años y mismos anchos, a la milésima de mm."""
    a, b = ancho_de(a).sort_index(), ancho_de(b).sort_index()
    return (len(a) == len(b)
            and np.array_equal(a.index.to_numpy(), b.index.to_numpy())
            and np.allclose(a.to_numpy(), b.to_numpy(), rtol=0,
                            atol=0.6 / _POR_MM))


def primer_cambio(medida, corregida) -> int | None:
    """Año donde empiezan a diferir, contado desde el extremo que no se movió.

    Insertar o quitar un anillo corre todos los años hacia un lado, así que casi
    todos difieren: el que interesa es el más cercano al extremo quieto. None si
    son iguales o si se movieron los dos extremos (un desfase de toda la serie).
    """
    a, b = ancho_de(medida).sort_index(), ancho_de(corregida).sort_index()
    if a.empty or b.empty or iguales(a, b):
        return None
    if a.index[-1] == b.index[-1]:
        anios = range(int(a.index[-1]), int(min(a.index[0], b.index[0])) - 1, -1)
    elif a.index[0] == b.index[0]:
        anios = range(int(a.index[0]), int(max(a.index[-1], b.index[-1])) + 1)
    else:
        return None
    for anio in anios:
        x, y = a.get(anio), b.get(anio)
        if x is None or y is None or abs(x - y) > 0.6 / _POR_MM:
            return anio
    return None


def _lista(nombres: list[str]) -> str:
    return "\n".join(f"  • {n}" for n in nombres[:8]) + (
        f"\n  … y {len(nombres) - 8} más" if len(nombres) > 8 else "")


def _preguntar(parent, lugar: str, corregidas: list[str],
               ajenas: list[str]) -> str:
    """«reemplazar», «dos» o «cancelar»."""
    partes = []
    if corregidas:
        partes.append(
            f"«{corregidas[0]}» se corrigió en {lugar} después de enviarla, y la "
            "medición también cambió. Si la reemplazas, esas correcciones se "
            "pierden." if len(corregidas) == 1 else
            f"En {lugar} se corrigieron estas series después de enviarlas, y "
            "la medición también cambió:\n\n" + _lista(corregidas)
            + "\n\nSi las reemplazas, esas correcciones se pierden.")
    if ajenas:
        partes.append(
            f"En {lugar} ya hay una serie llamada «{ajenas[0]}», con otros "
            "valores." if len(ajenas) == 1 else
            f"En {lugar} ya hay series con estos nombres, con otros valores:"
            "\n\n" + _lista(ajenas))
    caja = QMessageBox(parent)
    caja.setIcon(QMessageBox.Icon.Question)
    caja.setWindowTitle(f"Enviar a {lugar}")
    caja.setText("\n\n".join(partes) + "\n\n¿Qué quieres hacer?")
    varias = len(corregidas) + len(ajenas) > 1
    b_si = caja.addButton("Reemplazarlas" if varias else "Reemplazarla",
                          QMessageBox.ButtonRole.AcceptRole)
    b_dos = caja.addButton("Dejar las dos",
                           QMessageBox.ButtonRole.ActionRole)
    b_no = caja.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
    caja.setDefaultButton(b_dos)
    caja.setEscapeButton(b_no)
    caja.exec()
    return {b_si: "reemplazar", b_dos: "dos"}.get(caja.clickedButton(),
                                                  "cancelar")


def resolver(parent, envios: list[Envio], presentes: dict,
             de_medicion: dict[str, Envio], lugar: str) -> list[Paso] | None:
    """Con qué nombre queda cada envío entre las series `presentes`.

    `de_medicion` dice cuáles de ellas vinieron de una medición y cómo eran al
    llegar. Devuelve None si se cancela, sin haber cambiado nada; con «Dejar las
    dos», desliga de su radio a la que ya estaba.
    """
    from modulo_codatacion import nombre_repetido

    por_clave = {o.clave: n for n, o in de_medicion.items() if n in presentes}
    casos, corregidas, ajenas = [], [], []
    for e in envios:
        previa = por_clave.get(e.clave)
        nombre = e.nombre
        corregida = quieta = misma = False
        if previa is not None:
            enviada = de_medicion[previa].serie
            if de_medicion[previa].nombre == nombre:
                nombre = previa   # puede ser otro si se dejaron las dos
            sin_novedad = iguales(enviada, e.serie)
            tocada = not iguales(presentes[previa], enviada)
            # Si la medición sigue igual, volver a enviarla es solo ir a verla,
            # con las correcciones que se le hayan hecho.
            quieta = sin_novedad and (tocada or previa == nombre)
            corregida = tocada and not quieta
        if not quieta and nombre in presentes and nombre != previa:
            misma = iguales(presentes[nombre], e.serie)
            if not misma:
                ajenas.append(nombre)
        if corregida:
            corregidas.append(previa)
        casos.append((e, nombre, previa, corregida, quieta, misma))

    dos = False
    if corregidas or ajenas:
        respuesta = _preguntar(parent, lugar, corregidas, ajenas)
        if respuesta == "cancelar":
            return None
        dos = respuesta == "dos"

    pasos, usados = [], set()
    for e, nombre, previa, corregida, quieta, misma in casos:
        if quieta:
            pasos.append(Paso(e, previa, None, False))
            usados.add(previa)
            continue
        if corregida and dos:
            de_medicion[previa] = replace(de_medicion[previa],
                                          clave=e.clave + "·anterior")
            previa = None
        ocupados = usados | (set(presentes) - {previa} if dos else set())
        if nombre in ocupados and not misma:
            nombre = nombre_repetido(nombre, 2, usados | set(presentes))
        usados.add(nombre)
        pasos.append(Paso(e, nombre, previa if previa != nombre else None,
                          not misma))
    return pasos
