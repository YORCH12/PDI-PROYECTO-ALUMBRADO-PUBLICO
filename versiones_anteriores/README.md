# Versiones anteriores

Archivo histórico; **aquí no se desarrolla**. La versión actual está en `../alumbrado/` y se ejecuta con `../main.py`.

## v1/ (7 de diciembre de 2026)

Primera versión: interfaz y pipeline en un solo archivo (Otsu global, componentes conexas, GLCM, watershed).

- `alumbrado_v1.py`: sistema v1 completo, independiente del paquete actual.
  `cd versiones_anteriores/v1 && ../../venv/bin/python alumbrado_v1.py`
- `diagnostico_v1.py`: genera los mosaicos de `diagnostico/` a partir de `../../imagenes/`.
- `baseline_v1.csv`: vector de características v1. Se verificó el 9 de diciembre: v1 lo reproduce exactamente.
- `resultados/`: imágenes de salida de la v1.
