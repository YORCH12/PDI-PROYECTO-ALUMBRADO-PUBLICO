# Diagnóstico de alumbrado público nocturno — Equipo 5

Sistema de procesamiento digital de imágenes (OpenCV + NumPy, sin aprendizaje automático) que analiza fotografías nocturnas y clasifica el alumbrado de la zona transitable como **ILUMINACION_ADECUADA**, **ILUMINACION_PARCIAL**, **FALLA_ALUMBRADO_DETECTADA** o **INDETERMINADO**. Cada imagen se procesa en menos de 0.5 s (640×480).

## Qué hace

Analiza fotos nocturnas de calles y diagnostica si el alumbrado público funciona bien. Para cada foto:

1. Mide cuánta luz llega a las zonas por donde se camina o se circula (calles y banquetas).
2. Detecta las luminarias, es decir, los puntos brillantes con forma de lámpara.
3. Clasifica el alumbrado en uno de cuatro estados:
   - **Iluminación adecuada:** poca zona oscura y poca tenue, luz pareja y luminarias suficientemente cerca.
   - **Iluminación parcial:** hay zonas oscuras o tenues, pero sin huecos grandes.
   - **Falla de alumbrado:** mucha zona oscura, huecos grandes o tramos sin luminaria.
   - **Indeterminado:** no encontró calle, o la imagen es demasiado pequeña.
4. Genera un **mapa de riesgo**, que pinta lo oscuro y lo tenue sobre la foto, y un **vector de características** (30 datos) que se guarda en CSV. Incluye el diagnóstico de ruido y el contraste y la homogeneidad GLCM de la zona transitable.

Si la zona transitable detectada ocupa menos del 10 % de la imagen, muestra el aviso `zona_transitable_pequena_dibuja_ROI`: el estado es poco confiable y conviene marcar la calle a mano.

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

## Manual de usuario rápido

### 1. Abrir el programa
```bash
source venv/bin/activate
python main.py                 # ventana vacía
python main.py imagenes/       # ventana con las fotos ya cargadas
```

### 2. Diagnosticar fotos
1. Presiona **Agregar imágenes** o **Agregar carpeta**. Las fotos aparecen en la lista como `pendiente`.
2. Presiona **Diagnosticar todas** o, con una foto seleccionada, **Diagnosticar**.
3. Cada foto cambia de color en la lista: verde adecuada, amarillo parcial, rojo falla, gris indeterminado.
4. El recuadro inferior de la barra lateral muestra el estado y los datos clave de la foto seleccionada.

### 3. Revisar resultados
- **Resumen:** tabla con todas las fotos. Doble clic abre una.
- **Etapas:** los 6 pasos visuales, desde la original hasta las luminarias. En el panel 5, verde = transitable bien iluminada, amarillo = tenue, rojo = oscura, violeta = sombra de árboles (no se evalúa) y gris azulado = excluido (árboles, techos).
- **Mapa de riesgo:** la foto con las zonas peligrosas marcadas y su leyenda.
- **Características:** los 30 datos que se exportan.

### 4. Si la calle detectada no es correcta
1. Abre la pestaña **Zona transitable (ROI)**.
2. Marca el contorno de la calle con clics izquierdos.
3. Cierra el polígono con clic derecho.
4. Vuelve a presionar **Diagnosticar**.

**Limpiar ROI** regresa a la detección automática.

### 5. Ajustar parámetros (opcional)
Mueve los sliders y vuelve a diagnosticar. **Restaurar valores** regresa a los valores por defecto.
- Si detecta demasiadas luminarias falsas, sube el **área mínima**.
- Si considera "parcial" algo que debería ser falla, baja la **cobertura oscura parcial**.

### 6. Guardar
- **Exportar CSV:** agrega una fila por cada foto diagnosticada.
- **Mapas de riesgo:** guarda las imágenes `*_resultado.png` en la carpeta que elijas.

### Sin interfaz (muchas fotos a la vez)
```bash
python main.py lote carpeta_fotos/
```
Deja el CSV en `resultados/resultados.csv` y los mapas en `resultados/mapas_riesgo/`.

> **Limitación:** los umbrales no están calibrados con fotos reales etiquetadas, así que el estado es una estimación. Si la calle no se detecta bien, dibuja una ROI para obtener un diagnóstico más confiable.

## Interfaz gráfica (referencia completa)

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
| **Etapas** | Seis paneles del pipeline: original, luminancia L (mapa de calor), histograma con los umbrales, 4 niveles de luz, luz en la zona transitable (verde iluminada, amarillo tenue, rojo oscura, violeta sombra de árboles, gris azulado excluido; con leyenda) y luminarias candidatas (amarillo; las descartadas por caer en zona excluida, en gris). |
| **Mapa de riesgo** | Foto con el riesgo superpuesto, el contorno de la zona transitable, las luminarias, la ROI (magenta) y la leyenda. |
| **Características** | Las 30 columnas del vector que se exporta al CSV. |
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
├── docs/                   Bitácora, informe de auditoría y diagrama de flujo
├── prompts/                Prompts maestro usados para construir el proyecto
├── evidencia/              Evidencia de los puntos de control del desarrollo
└── versiones_anteriores/v1 Versión 1 original (independiente)
```

## Procedimiento (pipeline)

![Diagrama de flujo del pipeline](docs/diagrama_flujo_pipeline.jpeg)

El diagrama resume el flujo principal. La mediana ante ruido sal y pimienta, la textura GLCM y el aviso de zona transitable pequeña se describen en la tabla y en «Qué hace».

| Paso | Qué hace | Técnica | Módulo |
|---|---|---|---|
| 1. Entrada | Valida la imagen, la convierte a BGR uint8 y la reduce si mide más de 1600 px | Conversión de espacio de color, redimensionado | `io_imagen` |
| 2. Luminancia | Extrae el brillo real de cada píxel y lo suaviza. Si detecta ruido sal y pimienta (píxeles extremos aislados en más del 0.5 % de la imagen), aplica antes una mediana | Canal L de CIELAB, mediana 5×5, filtro gaussiano | `luminancia` |
| 3. Niveles de luz | Divide el brillo en oscuro, tenue, adecuado y sobreexpuesto | Otsu multinivel (3 umbrales) combinado con anclas fijas | `luminancia` |
| 4. Zonas excluidas | Quita árboles y techos, que son oscuros de forma natural. Un píxel con L ≥ 110 que no es claramente verde es piso iluminado y nunca se excluye | Color verde (LAB/HSV), textura, homogeneidad, líneas de Hough | `zonas` |
| 5. Zona transitable | Encuentra calles y banquetas, o usa la ROI dibujada. Separa la sombra de las copas (franja oscura o tenue pegada a un árbol), que no cuenta como falla | Baja saturación, cierre morfológico, bordes de Canny; apertura y dilatación para la sombra | `zonas` |
| 6. Luminarias | Detecta focos de luz y descarta los que caen en zonas excluidas o están rodeados de copa (≥ 50 % de su contorno) | White top-hat, componentes conexas, filtros de forma, watershed | `deteccion` |
| 7. Evaluación | Mide % oscuro, huecos oscuros, uniformidad, CV, distancia a la luminaria más cercana y textura de la zona transitable | Componentes conexas, transformada de distancia, GLCM (16 niveles, d = 1, 0°) | `evaluacion` |
| 8. Decisión | Compara las medidas (incluido el índice de riesgo, que suma lo tenue) con los umbrales y asigna el estado | Reglas configurables en `config.py` | `evaluacion` |
| 9. Salida | Mapa de riesgo, índice de riesgo (% oscuro + 0.55 · % tenue) y fila del CSV | | `evaluacion`, `exportacion` |

> Los umbrales de decisión no están calibrados con verdad de campo (ver `docs/`).
