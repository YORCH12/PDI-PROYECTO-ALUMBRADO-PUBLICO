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

## Interfaz gráfica

Ventana con tema oscuro (fondo negro). A la izquierda está la barra de controles y a la derecha las pestañas de resultados. Se ve igual en macOS, Windows y Linux.

### Barra lateral

| Sección | Controles | Qué hace |
|---|---|---|
| **Imágenes** | Agregar imágenes · Agregar carpeta | Carga una o varias fotos (jpg, jpeg, png, bmp) o todas las de una carpeta. Se ignoran los duplicados y los archivos `*_resultado.png` generados por el sistema. |
| | Lista de imágenes | Muestra cada foto con su estado en color: `adecuada` (verde), `parcial` (amarillo), `falla` (rojo), `indeterminado` o `pendiente` (gris). Al seleccionar una foto se muestran sus resultados. |
| | Diagnosticar · Diagnosticar todas | Procesan la foto seleccionada o la lista completa, con barra de progreso y sin congelar la ventana. |
| | Quitar · Limpiar lista | Quitan la foto seleccionada (también con la tecla Supr) o todas. |
| **Parámetros** | Área mínima de luminaria (px) | Tamaño mínimo de un brillo para considerarlo luminaria. |
| | Apertura morfológica (px) | Tamaño de la apertura que elimina ruido antes de contar luminarias. |
| | Sigma de suavizado | Suavizado gaussiano del canal L. |
| | Cobertura oscura parcial (%) | Porcentaje de zona transitable oscura a partir del cual ya no es «parcial». |
| | Distancia máx. a luminaria (px) | Distancia máxima permitida de un punto transitable a la luminaria más cercana. |
| | Restaurar valores | Vuelve a los valores de `alumbrado/config.py`. |
| **Exportar** | Exportar CSV | Agrega una fila por cada foto diagnosticada a un CSV, nuevo o existente. Rechaza archivos con columnas distintas, como los de la v1. |
| | Mapas de riesgo | Guarda en una carpeta el mapa de riesgo (`*_resultado.png`) de cada foto diagnosticada. |
| **Estado** | Recuadro de diagnóstico | Estado de la foto seleccionada (ADECUADA, PARCIAL, FALLA o INDETERMINADO), luminarias, % transitable, % oscuro, índice de riesgo, tiempo y avisos. |

Los parámetros se aplican al presionar **Diagnosticar**. Sus valores iniciales salen de `alumbrado/config.py`, así que la interfaz y el modo lote dan el mismo resultado por defecto.

### Pestañas

| Pestaña | Contenido |
|---|---|
| **Resumen** | Tabla con todas las fotos: estado, % transitable, % oscuro, índice de riesgo, luminarias, si usa ROI y tiempo. Doble clic sobre una fila abre esa foto en **Etapas**. |
| **Etapas** | Seis paneles del pipeline: original, luminancia L (mapa de calor), histograma con los umbrales, 4 niveles de luz, zona transitable (verde) y zona excluida (rojo), y luminarias candidatas (amarillo; las descartadas por caer en zona excluida, en gris). |
| **Mapa de riesgo** | Foto con el riesgo superpuesto, el contorno de la zona transitable, las luminarias, la ROI (magenta) y la leyenda. |
| **Características** | Las 29 columnas del vector que se exporta al CSV. |
| **Zona transitable (ROI)** | Para marcar a mano la calle cuando la detección automática falla (ver abajo). |

### Flujo típico

1. **Agregar carpeta**, o abrir la interfaz con `python main.py imagenes/`.
2. *(Opcional)* Ajustar los parámetros.
3. **Diagnosticar todas** y revisar la pestaña **Resumen**.
4. Doble clic en una foto para revisar sus **Etapas** y su **Mapa de riesgo**.
5. Si la zona transitable automática no es correcta, dibujar una ROI y volver a diagnosticar esa foto.
6. **Exportar CSV** y **Mapas de riesgo**.

### Dibujar una ROI

1. Selecciona la foto y abre la pestaña **Zona transitable (ROI)**.
2. Haz clic izquierdo sobre el contorno de la calle para ir marcando vértices.
3. Cierra el polígono con clic derecho, con doble clic o con **Cerrar polígono**. Hacen falta al menos 3 vértices. **Deshacer vértice** quita el último.
4. Presiona **Diagnosticar**. Desde ese momento, esa foto usa la ROI en lugar de la zona automática; en la columna «ROI» del resumen aparece «sí».
5. **Limpiar ROI** vuelve a la detección automática.

Al dibujar o borrar una ROI, el diagnóstico anterior de esa foto se descarta, porque ya no corresponde a la zona marcada.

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
│   └── ui/                 app.py (ventana y acciones) y tema.py (colores, fuente, textos)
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
