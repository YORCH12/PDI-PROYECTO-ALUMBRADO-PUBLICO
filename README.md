# Diagnóstico de alumbrado público nocturno — Equipo 5

Sistema de procesamiento digital de imágenes (OpenCV + NumPy, sin aprendizaje automático) que analiza fotografías nocturnas y clasifica el alumbrado de la zona transitable como **ILUMINACION_ADECUADA**, **ILUMINACION_PARCIAL**, **FALLA_ALUMBRADO_DETECTADA** o **INDETERMINADO**. Cada imagen se procesa en menos de 0.5 s (640×480).

## Instalación

Requiere **Python ≥ 3.10 con Tk 8.6 o superior**. En macOS, el Python 3.9 de Apple trae Tk 8.5, que ya no funciona: usa el Python de Homebrew o el de python.org.

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Uso

```bash
python main.py                         # interfaz gráfica
python main.py foto1.jpg carpeta/      # interfaz con esas imágenes ya cargadas
python main.py lote [carpeta]          # sin interfaz: imagenes/ -> resultados/resultados.csv + mapas
python main.py pruebas                 # pruebas sintéticas
```

### Interfaz

1. **Agregar imágenes** o **Agregar carpeta**. Las imágenes aparecen en la lista con un icono de estado: ✔ adecuada, ◐ parcial, ⚠ falla, ? indeterminado.
2. *(Opcional)* En la pestaña **Zona transitable (ROI)**, marca la calle con clics (clic derecho para cerrar). Con ROI, el diagnóstico usa esa zona en lugar de la detección automática.
3. **Diagnosticar** procesa la imagen seleccionada; **Diagnosticar todas** procesa la lista completa.
4. Revisa los resultados en las pestañas **Resumen** (todas las imágenes; doble clic abre una), **Etapas**, **Mapa de riesgo** y **Características**.
5. **CSV** agrega una fila por cada imagen diagnosticada; **Mapas de riesgo** guarda los PNG.

Los controles de parámetros parten de los valores de `alumbrado/config.py`, así que la interfaz y el lote dan el mismo resultado por defecto.

## Estructura

```
├── main.py                 Punto de entrada (UI / lote / pruebas)
├── alumbrado/
│   ├── config.py           PipelineConfig (todos los parámetros) y CSV_COLUMNS
│   ├── io_imagen.py        Leer/guardar (rutas con acentos) y preparar imagen
│   ├── luminancia.py       Canal L CIELAB, Otsu multinivel vectorizado, 4 niveles de luz
│   ├── deteccion.py        Top-hat, filtros de forma, descarte en zonas excluidas, watershed
│   ├── zonas.py            Exclusión (vegetación, techos) y zona transitable / ROI
│   ├── evaluacion.py       Métricas de falla, decisión de estado, mapa e índice de riesgo
│   ├── pipeline.py         procesar_imagen() -> ResultadoPipeline
│   ├── exportacion.py      Vector de características y CSV (compartido UI/lote)
│   ├── lote.py             Procesamiento por carpeta
│   └── ui/                 app.py (ventana) y tema.py (colores, textos)
├── tests/test_sinteticos.py
├── imagenes/               Fotos de prueba (prueba_minima/: 72×40, fuera de calibración)
├── resultados/             CSV y mapas generados por el lote
├── docs/                   Bitácora e informe de auditoría
├── evidencia/              Evidencia de los puntos de control del desarrollo
└── versiones_anteriores/v1 Versión 1 original (independiente)
```

## Pipeline

1. **Entrada:** valida la imagen, la convierte a BGR uint8 y limita la resolución a `max_lado`.
2. **Luminancia:** canal L de CIELAB con suavizado gaussiano. Otsu de 3 umbrales combinado con anclas absolutas → oscuro / tenue / adecuado / sobreexpuesto.
3. **Zonas:** se excluyen vegetación y techos; la zona transitable es automática (baja saturación + morfología) o la ROI dibujada.
4. **Luminarias:** white top-hat con embudo de forma (área, circularidad, excentricidad, prominencia, contraste). Se descartan los brillos cuyo centroide cae en zona excluida.
5. **Evaluación:** % oscuro y tenue, huecos oscuros, uniformidad, CV y distancia máxima a luminaria → estado, índice de riesgo (oscuro + 0.55·tenue) y mapa de riesgo.

> Los umbrales de decisión no están calibrados con verdad de campo (ver `docs/`).
