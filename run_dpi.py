#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
run_dpi.py — Lanzador de DPI con pantalla de inicio.

Punto de entrada principal. Muestra la pantalla de inicio
(pantalla_inicio.py) mientras se cargan los módulos pesados.

Uso:  python run_dpi.py
"""

import sys
import os
import logging

logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def main():
    from PyQt6.QtWidgets import QApplication

    from constantes import configurar_aplicacion
    # La escala de la interfaz solo se puede fijar antes de crear la app.
    from modulo_interfaz import aplicar_escala_al_iniciar
    aplicar_escala_al_iniciar()
    app = QApplication(sys.argv)
    configurar_aplicacion(app)

    from pantalla_inicio import PantallaInicio
    inicio = PantallaInicio()
    inicio.show()
    inicio.cargar()

    inicio.avanzar("Preparando la ventana", 1.0)
    from main_anillos import VentanaAnillos
    ventana = VentanaAnillos()
    inicio.avanzar("Listo", 1.0, listo=True)
    ventana.show()
    inicio.terminar(ventana)
    sys.exit(app.exec())


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        pass
    except Exception:
        # El registro va a la carpeta personal: la del programa no es
        # escribible una vez instalado (Archivos de programa en Windows,
        # /usr/lib en Linux), y ahí este mismo bloque fallaba. Después se
        # relanza el error, para que el .exe muestre su aviso en vez de
        # cerrarse sin decir nada.
        import tempfile
        import traceback
        for carpeta in (os.path.expanduser("~"), tempfile.gettempdir()):
            try:
                with open(os.path.join(carpeta, "DPI_crash_log.txt"), "w",
                          encoding="utf-8") as f:
                    traceback.print_exc(file=f)
                break
            except OSError:
                continue
        raise
