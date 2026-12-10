"""Punto de entrada del sistema de diagnostico de alumbrado publico nocturno.

Uso:
    python main.py                      # abre la interfaz grafica
    python main.py foto.jpg carpeta/    # abre la interfaz con esas imagenes cargadas
    python main.py lote [carpeta]       # procesa una carpeta (por defecto: imagenes/)
    python main.py pruebas              # ejecuta las pruebas sinteticas
"""
import argparse
import logging
import os
import sys

RAIZ = os.path.dirname(os.path.abspath(__file__))


def main() -> int:
    parser = argparse.ArgumentParser(description="Diagnóstico de alumbrado público nocturno")
    if len(sys.argv) > 1 and sys.argv[1] not in ("lote", "pruebas", "-h", "--help"):
        from alumbrado.ui.app import ejecutar
        ejecutar(sys.argv[1:])
        return 0
    sub = parser.add_subparsers(dest="comando")
    lote = sub.add_parser("lote", help="Procesar todas las imágenes de una carpeta")
    lote.add_argument("carpeta", nargs="?", default=os.path.join(RAIZ, "imagenes"))
    lote.add_argument("--csv", default=os.path.join(RAIZ, "resultados", "resultados.csv"))
    lote.add_argument("--salida", default=os.path.join(RAIZ, "resultados", "mapas_riesgo"))
    sub.add_parser("pruebas", help="Ejecutar pruebas sintéticas")
    args = parser.parse_args()

    if args.comando == "lote":
        logging.basicConfig(level=logging.INFO, format="%(message)s")
        from alumbrado.lote import ejecutar_lote
        filas = ejecutar_lote(args.carpeta, args.csv, args.salida)
        print(f"{len(filas)} imágenes procesadas -> {args.csv}")
        return 0
    if args.comando == "pruebas":
        from tests.test_sinteticos import main as pruebas
        return pruebas()

    from alumbrado.ui.app import ejecutar
    ejecutar()
    return 0


if __name__ == "__main__":
    sys.exit(main())
