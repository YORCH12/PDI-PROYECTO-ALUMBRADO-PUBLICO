# Bitacora de implementacion

> **Nota (9 dic, reorganización):** esta bitácora registra el desarrollo paso a paso; las cifras de cada
> sección corresponden al estado del código en ese momento. `config.py` y `pipeline.py` ahora viven en
> `alumbrado/` (divididos por etapa) y los scripts generadores de `evidencia/` se retiraron. El estado
> vigente y los resultados actuales están en la sección final y en
> [AUDITORIA_Y_REORGANIZACION_2026-12-09.md](AUDITORIA_Y_REORGANIZACION_2026-12-09.md).

## Paso 1 — Configuracion, estructura y entrada robusta

- **Paso:** Configuracion centralizada y conversion de entrada.
- **Archivos:** [config.py](/Users/makak/Documents/ESCOM/5%20Semestre/Procesamiento%20Digital%20de%20Imagenes/PROYECTO/config.py), [pipeline.py](/Users/makak/Documents/ESCOM/5%20Semestre/Procesamiento%20Digital%20de%20Imagenes/PROYECTO/pipeline.py).
- **Parametros:** `w0=640`, `h0=480`, `max_lado=1600`, `min_lado=32`.
- **Resultado:** Vacío, negro, blanco, 1x1, RGBA y escala de grises no lanzaron excepciones. Todas las imágenes válidas quedaron en `uint8` BGR; 1x1 recibió `imagen_menor_que_min_lado`.
- **Problemas encontrados:** El esqueleto del pipeline conserva `INDETERMINADO` hasta completar las etapas.
- **Decisiones tomadas:** Canal alfa compuesto sobre negro; escala de grises convertida a BGR; tamaño menor no se amplía.

## Paso 2 — Luminancia absoluta y mapa de calor

- **Paso:** Canal L CIELAB original, suavizado gaussiano escalado y mapa INFERNO.
- **Archivos:** [pipeline.py](/Users/makak/Documents/ESCOM/5%20Semestre/Procesamiento%20Digital%20de%20Imagenes/PROYECTO/pipeline.py).
- **Parametros:** `sigma_base=1.5`, referencia `640x480`, gamma visual `1.0`.
- **Resultado:** arboles L suavizado 5–240 (sigma 1.4987); edificio 2–253 (sigma 1.5); rail 0–244 (sigma 1.2093); cuadradono 0–206 (sigma 0.375).
- **Problemas encontrados:** La luminancia original contiene artificialmente 255 en tres fotos por saturación, pero L suavizado eliminó esa saturación en arboles/edificio/rail. `cuadradono` no alcanzó 255.
- **Decisiones tomadas:** Gamma y CLAHE no modifican las métricas; el mapa INFERNO es exclusivamente visual.

## Correccion del Punto de Control 1 — Metodos de deteccion

- **Archivos:** [pipeline.py](/Users/makak/Documents/ESCOM/5%20Semestre/Procesamiento%20Digital%20de%20Imagenes/PROYECTO/pipeline.py), [config.py](/Users/makak/Documents/ESCOM/5%20Semestre/Procesamiento%20Digital%20de%20Imagenes/PROYECTO/config.py), [evidencia/paso_04/](/Users/makak/Documents/ESCOM/5%20Semestre/Procesamiento%20Digital%20de%20Imagenes/PROYECTO/evidencia/paso_04).
- **Causa raiz top-hat:** el kernel previo de 5 px era menor que el halo a detectar y la resta se umbralizaba dos veces. La respuesta se saturaba a menudo o quedaba sin positivo. Se corrigio con kernel base 25 px, escalado con limites 25–61 px y umbral Otsu con fallback a respuesta positiva directa.
- **Causa raiz maximos locales:** la ventana/dilatacion elegida encontraba planicies y unas pocas mesetas, mientras la apertura final eliminaba casi todas. Se corrigio usando prominencia `L - Gaussiano(L)` y dilatacion leve de los picos, con umbral Otsu y P35 solo si Otsu devuelve cero.
- **Causa raiz adaptativo:** no habia bug de cero: la ventana local devolvia candidatos reales segun su propia respuesta. Sigue siendo el menor numero final en las fotos y la mejor prueba sintética, pero requiere exclusion posterior para calles y techos.
- **Embudo real:** top-hat produjo 167/120/98 finales en arboles/edificio/rail; maximos produjo 119/86/114; adaptativo produjo 23/17/26.
- **Union/interseccion:** union 226/171/154 componentes conexas en arboles/edificio/rail; interseccion de los tres metodos 7/2/5 componentes. La union mejora cobertura pero multiplicaria falsos positivos; la interseccion mejora precision a costa de recall.
- **Decision propuesta:** no fijar todavia un unico detector sin exclusion. Provisionalmente conservar top-hat como base de recall y maximos como confirmacion secundaria; evaluar union/intersection despues del paso 5. La interseccion de top-hat y maximos es mas conservadora que una union.
- **Cuantizacion:** los Otsu crudos fueron 50/96/149 (arboles), 35/90/152 (edificio), 36/86/152 (rail), 37/86/138 (cuadradono). Los finales fueron 47/93/149, 40/90/152, 40/88/152 y 41/88/138. El primer umbral mezcla ancla 45 y Otsu por promedio; el segundo mezcla ancla 90 y Otsu; el tercero es max(Otsu3, 90).

## Correccion condicionada del Punto de Control 1

- **Diff final de parametros:** [evidencia/paso_04/config_diff.txt](/Users/makak/Documents/ESCOM/5%20Semestre/Procesamiento%20Digital%20de%20Imagenes/PROYECTO/evidencia/paso_04/config_diff.txt).
- **area_min_px_ref:** final 20 px² en 640×480 y escalado por s²; evita dependencias a resolución absoluta sin ajustarse al tamaño de los tres círculos sintéticos.
- **circularidad_min/excentricidad_max:** final 0.20/0.95; conservan halos reales deformados y descartan formas extremas.
- **contraste_local_min:** final 5 niveles L sobre vecindario local; evita puntos débiles sin forzar luminancia absoluta.
- **prominencia_minima:** final 8 niveles; complementa máximos locales para que no dependa solo de dilatación circular.
- **top_hat_kernel_base:** final 25 px escalado 25–61 px; reemplaza el kernel previo 31 px sin optimizar exclusivamente la prueba sintética.

## Correcion de embudo y top-hat

- La ejecucion previa mostraba rail en 98 en un resumen y 99 en otro; el valor reproducible posterior al arreglo del maximo es 98 finales. La discrepancia provenia de resultados almacenados antes de la ultima correccion del umbral top-hat y no de una doble apertura.
- En adaptativo, la apertura puede aumentar el numero de componentes porque transforma la mascara binaria antes de connectedComponentsWithStats y puede separar fragmentos conectados por apertura en direcciones estrechas. Por ello los componentes brutos no tienen que ser siempre >= tras_apertura.
- Los blobs de máximos locales reciben ahora prominencia minima: arboles queda en 119 finales, edificio 86 y rail 114. La circularidad y excentricidad siguen presentes, pero ya no son los únicos filtros discriminantes.
- Conteos finales actuales top-hat ∩ máximos: arboles 62, edificio 39, rail 68, cuadradono 2.
- Conteos finales actuales top-hat ∪ máximos: arboles 224, edificio 167, rail 143, cuadradono 19.

## Cuantizacion D

- La cuantizacion es una heuristica promediada: U1=(Otsu1+45)/2, U2=(Otsu2+90)/2 y U3=max(Otsu3,90).
- Los umbrales no son aprendizaje ni percentiles puros: permiten anclas absolutas sin dejar que una escena uniforme produzca siempre 20% oscuro.
- Cuadradono tiene 72×40 y se conserva como prueba mínima; sus cortes Otsu no son representativos del dataset y no deben calibrar por sí solos.

## Paso 5 — Exclusión por naturaleza

- Se implemento combinación ponderada de vegetacion y techo:
  - Vegetacion: 55% pista LAB/HSV verde + 45% desviación local finamente variable.
  - Techo: 45% oscuridad + 35% homogeneidad + 20% rectilineidad Canny/Hough.
- Umbral combinado: suma ponderada >=1.50.
- Porcentaje excluido observado: arboles 9.2085%, edificio 2.7155%, rail 7.3812%, cuadradono 0%.
- Evidencia individual: [evidencia/paso_08/edificio/exclusion.png](/Users/makak/Documents/ESCOM/5%20Semestre/Procesamiento%20Digital%20de%20Imagenes/PROYECTO/evidencia/paso_08/edificio/exclusion.png), [evidencia/paso_08/edificio/vegetacion.png](/Users/makak/Documents/ESCOM/5%20Semestre/Procesamiento%20Digital%20de%20Imagenes/PROYECTO/evidencia/paso_08/edificio/vegetacion.png), [evidencia/paso_08/edificio/techo.png](/Users/makak/Documents/ESCOM/5%20Semestre/Procesamiento%20Digital%20de%20Imagenes/PROYECTO/evidencia/paso_08/edificio/techo.png).

## Pasos 6–8 — Transitables, fallo y riesgo

- ROI manual se probó con un polígono central de 4 vértices en edificio; produjo 76102 píxeles transitables.
- Una imagen vacía de transitabilidad produjo 0 píxeles y no lanzó excepciones.
- Los estados iniciales quedaron como FALLA_ALUMBRADO_DETECTADA en las cuatro fotos; cuadradono no es representativo y exige calibración posterior.
- El mapa de riesgo registró 0 píxeles fuera de transitable \ exclusion.
- Tabla completa: [evidencia/paso_08/resultados_control2.csv](/Users/makak/Documents/ESCOM/5%20Semestre/Procesamiento%20Digital%20de%20Imagenes/PROYECTO/evidencia/paso_08/resultados_control2.csv).

## Correccion del Punto de Control 2

- **Exclusion por pistas:** se separaron color verde, textura local, techo homogeneo y Hough en mascaras individuales. Hough funciona: arboles 645 lineas, edificio 289, rail 158 y cuadradono 9. Evidencia: [exclusion_pistas.csv](/Users/makak/Documents/ESCOM/5%20Semestre/Procesamiento%20Digital%20de%20Imagenes/PROYECTO/evidencia/paso_control2/exclusion_pistas.csv).
- **Ajuste de exclusion:** se cambió el umbral combinado ponderado de 1.50 a 1.35. Se desactivo la regla K de N con un K=99 conservador porque las pruebas 2/4 y 3/4 excluían demasiada vegetación texturada. Con el umbral 1.35, la exclusion final fue arboles 30.6572%, edificio 8.7279%, rail 14.5822%, cuadradono 9.8611%.
- **Interpretacion:** edificio tenia poca pista verde (0.403%) pero 54.3717% techo homogeneo y 19.6816% Hough; rail tenia 54.184% textura y 44.6545% techo homogeneo. Por ello el final de rail sube a 14.5822% sin confirmar que toda linea recta sea techo.
- **Huecos:** se añadieron `hueco_area_min_px_ref=40` y cierre morfologico base 5 px, escalados por s² y resolución. arboles paso de 53 a 7 huecos, edificio de 386 a 65, rail de 341 a 49 y cuadradono de 18 a 17. El hueco máximo paso a porcentajes: arboles 1.4182%, edificio 1.9567%, rail 5.3427%, cuadradono 17.5691%.
- **Uniformidad:** se añadió fraccion oscura por ventanas locales y distancia máxima a luminaria. Los umbrales de estado ahora complementan CV con estas medidas.
- **Sensibilidad:** propuesta, conservadora y solo-cobertura no lograron transformar edificio/rail/cuadradono en estados consistentes sin tocar evidencia visual. Rail puede pasar a ADECUADA solo en una configuración permisiva. Los valores siguen sin calibrarse con verdad de campo.
- **Detector en zona valida:** top-hat quedó con arboles 21, edificio 86 y rail 59 finales; máximos con 4, 66 y 75; adaptativo con 2, 16 y 17. Por cobertura y control visual provisional, top-hat sigue como detector provisional hasta el punto de control 2 aprobado.
- **Pruebas sintéticas:** calle adecuada obtuvo ADECUADA; calle con tramo apagado obtuvo FALLA_ALUMBRADO_DETECTADA. Evidencia: [synthetic_adequate.png](/Users/makak/Documents/ESCOM/5%20Semestre/Procesamiento%20Digital%20de%20Imagenes/PROYECTO/evidencia/paso_12/synthetic_adequate.png), [synthetic_failure.png](/Users/makak/Documents/ESCOM/5%20Semestre/Procesamiento%20Digital%20de%20Imagenes/PROYECTO/evidencia/paso_12/synthetic_failure.png).
- **Hueco ±5%:** el tramo sintético tenía 5000 px esperados y el cierre filtro reportó 5000 px: PASS.
- **ROI:** el polígono se comparó con el área transitables menos exclusion; el valor producido fue consistente con la intersección calculada y PASS.
- **Calibracion pendiente:** los umbrales de estado siguen sin calibrar con verdad de campo. No se considera verificado que ninguna fotografia real sea adecuadamente iluminada solo por su estado.

## Ajustes de exclusión y color del control posterior

- Se redujo el peso de textura de 0.45 a 0.25 y se combinó con baja luminancia: `textura_baja_luz = textura_alta * (L < 140)`.
- Alternativas evaluadas para vegetación: canal `a` LAB, HSV verde, relación a/b aproximada y saturación × baja luminancia.
- La combinación nocturna prevaleció sobre una sola pista HSV porque el 0.4–1.0% verde puro no discrimina vegetación en imágenes amarillas.
- Se mantuvo K de N con K=3 como respaldo conservador; no se usa como único criterio.
- El umbral combinado quedó en 1.35, a calibrar sin verdad de campo.

## Paso 9 — Watershed opcional

- Implementado como refinamiento de candidatos fusionados con distancia L2, 45% del máximo y máximos locales como semillas.
- Marcadores convertidos a int32; máscara de entrada uint8.
- Prueba sintética: dos círculos solapados producen 2 regiones y PASS.
- Watershed no constituye el conteo oficial.

## Paso 10 — UI y controles

- `alumbrado.py` llama a `pipeline.py` con PipelineConfig.
- Se añadieron sliders de área máxima, apertura, sigma y cobertura oscura.
- Las pestañas y resultado final consumen mapas de calor, niveles, exclusion y riesgo.
- La exportación CSV usa CSV_COLUMNS compartido y advertencia ante encabezados incompatibles.

## Control 3 — verificación final

- Pruebas sintéticas: 13/13 PASS.
- Lote v2 ejecutado: resultados en [resultado_v2.csv](/Users/makak/Documents/ESCOM/5%20Semestre/Procesamiento%20Digital%20de%20Imagenes/PROYECTO/resultado_v2.csv).
- Comparación v1/v2: [comparacion_v1_v2.csv](/Users/makak/Documents/ESCOM/5%20Semestre/Procesamiento%20Digital%20de%20Imagenes/PROYECTO/comparacion_v1_v2.csv).
- Tiempos en las 4 fotos: arboles 13.3403 s; edificio 13.9753 s; rail 13.9369 s; cuadradono 12.4133 s.
- La mayor parte del tiempo corresponde a la búsqueda exhaustiva de Otsu multinivel.
- Cuadradono queda excluido de la calibración por su tamaño 72×40.

## Reorganización, optimización y UI (9 dic, tarde)

- **Cifras vigentes de exclusión:** arboles 46.89 %, edificio 13.96 % y rail 20.22 %. Sustituyen a las de la sección «Corrección del Punto de Control 2» (30.66/8.73/14.58 %), que ya estaban desactualizadas.
- **Huecos filtrados vigentes:** arboles 5, edificio 61, rail 52.
- **Otsu multinivel vectorizado** con sumas acumuladas: mismos umbrales en 0.015 s, frente a ~13 s. El tiempo total por imagen bajó a 0.1–0.4 s.
- **Detector:** queda solo top-hat. Los candidatos cuyo centroide cae en zona excluida se descartan: arboles 167 → 121, edificio 120 → 114, rail 98 → 75. Los estados no cambiaron (ADECUADA / FALLA / FALLA).
- **Índice de riesgo** = % oscuro + 0.55 · % tenue (arboles 30.46, edificio 23.79, rail 29.68).
- **UI:** varias imágenes o carpeta, ROI por clics, diagnóstico por lote con progreso, resumen, exportación de CSV y mapas.
- **Entorno:** Python 3.14 / Tk 9.1. El Tk 8.5 del Python de Apple no funciona en este macOS.
- **Pruebas:** 22/22 PASS.

## Paso 11 — Rediseño visual de la interfaz

- **Paso:** legibilidad y tema oscuro de la interfaz gráfica.
- **Archivos:** [alumbrado/ui/app.py](../alumbrado/ui/app.py), [alumbrado/ui/tema.py](../alumbrado/ui/tema.py), [README.md](../README.md).
- **Problema encontrado:** en macOS, el texto de los botones no se leía. `tk.Button` ignora `bg` en macOS y dibuja el botón nativo claro, así que el texto blanco quedaba sobre fondo blanco. Además, la fuente «Segoe UI» no existe en macOS, así que Tk la sustituía por otra con medidas distintas y algunas etiquetas («Agregar imágenes», «Agregar carpeta») se cortaban.
- **Decisiones tomadas:**
  - Los botones se reemplazaron por etiquetas (`tk.Label`) con clic y cambio de color al pasar el mouse. Respetan el color de fondo en macOS, Windows y Linux.
  - Se eliminaron los emojis de botones y estados. Los estados se muestran como texto: «ILUMINACIÓN ADECUADA», «ILUMINACIÓN PARCIAL», «FALLA DE ALUMBRADO», «INDETERMINADO».
  - La lista de imágenes muestra el estado como texto de color: verde adecuada, amarillo parcial, rojo falla, gris indeterminado o pendiente.
  - La fuente se elige según el sistema operativo: Helvetica Neue en macOS, Segoe UI en Windows y DejaVu Sans en Linux. Se aumentó a 10–11 pt.
- **Parámetros visuales (tema):**

  | Elemento | Color |
  |---|---|
  | Fondo general | `#000000` |
  | Barra lateral / cabecera | `#0D0D0F` |
  | Botones, listas y campos | `#18181B` |
  | Bordes y separadores | `#2A2A2E` |
  | Acento (botón primario, selección) | `#1D4ED8` |
  | Texto principal / secundario | `#E4E4E7` / `#71717A` |
  | Estados | adecuada `#22C55E`, parcial `#EAB308`, falla `#EF4444` |

- **Ajustes de distribución:**
  - La barra lateral pasó de 290 a 330 px y sus botones se acomodan en columnas de igual ancho.
  - La lista de imágenes muestra 6 filas.
  - La ventana mide 1400×900 (mínimo 1150×820).
  - Las pestañas, tablas, barras de desplazamiento, sliders, barra de progreso y la leyenda del mapa de riesgo usan el mismo tema oscuro.
- **Sin cambios funcionales:** el pipeline, los parámetros por defecto, el vector CSV y las acciones de la interfaz (agregar, diagnosticar, ROI, exportar) no cambiaron.
- **Resultado:** pendiente de confirmar visualmente en la ventana real. Las pruebas sintéticas no se re-ejecutaron después de este cambio, que solo afecta a la presentación.

## Paso 12 — Documentación: manual de usuario

- **Paso:** redactar el manual de usuario y la descripción del procedimiento.
- **Archivos:** [README.md](../README.md) (secciones «Qué hace», «Manual de usuario rápido», «Interfaz gráfica (referencia completa)» y «Procedimiento (pipeline)») y esta bitácora.
- **Decisión:** el README es la versión de referencia del manual. Aquí se copia para que la bitácora quede completa por sí sola; si el manual cambia, primero se actualiza el README.

### Manual de usuario

**Instalación (una sola vez).** Requiere Python 3.10 o superior con Tk 8.6 o superior. En macOS no sirve el Python 3.9 de Apple; usa el de Homebrew o el de python.org.

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

**1. Abrir el programa**

```bash
source venv/bin/activate
python main.py                 # ventana vacía
python main.py imagenes/       # ventana con las fotos ya cargadas
```

**2. Diagnosticar fotos**

1. Presiona **Agregar imágenes** o **Agregar carpeta**. Las fotos aparecen en la lista como `pendiente`.
2. Presiona **Diagnosticar todas** o, con una foto seleccionada, **Diagnosticar**.
3. Cada foto cambia de color en la lista: verde adecuada, amarillo parcial, rojo falla, gris indeterminado.
4. El recuadro inferior de la barra lateral muestra el estado y los datos clave de la foto seleccionada.

**3. Revisar resultados**

- **Resumen:** tabla con todas las fotos. Doble clic abre una.
- **Etapas:** los 6 pasos visuales, desde la original hasta las luminarias.
- **Mapa de riesgo:** la foto con las zonas peligrosas marcadas y su leyenda.
- **Características:** los 30 datos que se exportan al CSV.

**4. Si la calle detectada no es correcta (ROI)**

1. Abre la pestaña **Zona transitable (ROI)**.
2. Marca el contorno de la calle con clics izquierdos. **Deshacer vértice** quita el último.
3. Cierra el polígono con clic derecho, con doble clic o con **Cerrar polígono**. Hacen falta al menos 3 vértices.
4. Vuelve a presionar **Diagnosticar**.

**Limpiar ROI** regresa a la detección automática. Al dibujar o borrar una ROI, el diagnóstico anterior de esa foto se descarta.

**5. Ajustar parámetros (opcional)**

Mueve los sliders y vuelve a diagnosticar. **Restaurar valores** regresa a los valores de `alumbrado/config.py`.

| Parámetro | Para qué sirve |
|---|---|
| Área mínima de luminaria (px) | Súbelo si aparecen demasiadas luminarias falsas. |
| Apertura morfológica (px) | Elimina ruido antes de contar luminarias. |
| Sigma de suavizado | Suavizado del brillo; más alto, menos ruido y menos detalle. |
| Cobertura oscura parcial (%) | Bájalo si clasifica como «parcial» algo que debería ser falla. |
| Distancia máx. a luminaria (px) | Distancia máxima aceptable de un punto de la calle a la luminaria más cercana. |

**6. Guardar**

- **Exportar CSV:** agrega una fila por cada foto diagnosticada. Rechaza archivos con columnas distintas, como los de la v1.
- **Mapas de riesgo:** guarda las imágenes `*_resultado.png` en la carpeta que elijas.

**Sin interfaz (muchas fotos a la vez)**

```bash
python main.py lote carpeta_fotos/
```

Deja el CSV en `resultados/resultados.csv` y los mapas en `resultados/mapas_riesgo/`.

**Interpretación de los estados**

| Estado | Significado |
|---|---|
| Iluminación adecuada | Poca zona oscura, luz pareja y luminarias suficientemente cerca. |
| Iluminación parcial | Hay zonas oscuras o tenues, pero sin huecos grandes. |
| Falla de alumbrado | Mucha zona oscura, huecos grandes o tramos sin luminaria. |
| Indeterminado | No se encontró zona transitable, o la imagen es demasiado pequeña (menos de 32 px por lado). |

> **Limitación:** los umbrales no están calibrados con fotos reales etiquetadas, así que el estado es una estimación. Si la calle no se detecta bien, dibuja una ROI para obtener un diagnóstico más confiable.

- **Resultado:** manual disponible en el README y en esta bitácora.

## Paso 13 — Corrección de falsos positivos y negativos (reportes de Img04 e Img05)

- **Origen:** dos observaciones del equipo.
  - **Img05 (falso positivo):** el panel 5 pintaba en verde zonas que a simple vista están mal iluminadas, como la sombra junto al árbol de la parte superior.
  - **Img04 (falso negativo):** el centro de la plaza salía en rojo («falta de luz») aunque está bien iluminado.
- **Verificación (antes de corregir):**
  - El verde del panel 5 significaba «transitable» sin importar la luz: en Img05, el 28.8 % de ese verde era oscuro o tenue.
  - El rojo significaba «excluido» (árbol o techo), no «oscuro». En Img04, el 27.6 % de lo excluido tenía luz adecuada o sobreexpuesta. Venía de líneas de Hough espurias sobre el adoquín y el follaje, y de la regla de 3 pistas.
  - La decisión solo miraba el % oscuro: arboles salía ADECUADA con el 45.8 % de lo transitable tenue.
  - 39 de los 67 «luminarias» de Img05 eran brillos dentro de la copa.
- **Cambios:**
  1. **Panel 5 («Luz en zona transitable»):** verde iluminada, amarillo tenue, rojo oscura, violeta sombra de árboles, gris azulado excluido, con leyenda. Colores en `tema.ZONAS_LUZ` ([app.py](../alumbrado/ui/app.py), [tema.py](../alumbrado/ui/tema.py)).
  2. **Exclusión:** un píxel con L ≥ `exclusion_l_iluminada` (110) que no es claramente verde (LAB y HSV a la vez) nunca se excluye ([zonas.py](../alumbrado/zonas.py)).
  3. **Sombra de oclusión:** píxel transitable oscuro o tenue a ≤ 8 px (escalados) de una copa grande, es decir, un componente de la exclusión tras una apertura con área ≥ 0.3 % de la imagen. Queda fuera de las métricas, de la decisión y del mapa de riesgo. Se reporta en la nueva columna CSV `porcentaje_sombra_oclusion` (30 columnas) ([zonas.py](../alumbrado/zonas.py), [pipeline.py](../alumbrado/pipeline.py)).
  4. **Luminarias:** se descarta el candidato cuyo anillo de 4 px tenga ≥ 50 % de exclusión ([deteccion.py](../alumbrado/deteccion.py)).
  5. **Decisión:** ADECUADA exige además índice de riesgo ≤ 25, y PARCIAL ≤ 40 ([evaluacion.py](../alumbrado/evaluacion.py)).
- **Descartado:**
  - **Volver a filtrar por L lo que agrega el cierre morfológico de la zona transitable:** borraría los tramos de calle realmente apagados (L < 35), que son justo las fallas.
  - **Incluir como transitable el piso con luz cálida (sodio) saturado:** también metía copas iluminadas desde arriba. Para esos casos se usa la ROI.
  - **Restringir el tono verde a hue ≥ 25:** desexcluía las copas oscuras de noche. La protección por luz ya resuelve el pavimento.
- **Resultado** (`evidencia/paso_13/comparacion_antes_despues.csv`, más paneles 5 y de luminarias antes/después):

| Imagen | Estado antes → después | Excluido con luz % | Luminarias | Sombra % |
|---|---|---|---|---|
| Eq5_Img04 | PARCIAL → ADECUADA | 27.65 → 14.24 | 90 → 81 | 0.04 |
| Eq5_Img05 | PARCIAL → PARCIAL | 21.36 → 9.59 | 67 → 43 | 1.35 |
| Eq5_Img06 | FALLA → FALLA | 5.38 → 3.80 | 122 → 74 | 0.00 |
| arboles | ADECUADA → PARCIAL | 21.96 → 10.58 | 121 → 62 | 0.80 |
| edificio | FALLA → FALLA | 16.42 → 8.03 | 114 → 99 | 0.00 |
| rail | FALLA → FALLA | 16.73 → 9.78 | 75 → 67 | 0.95 |

- **Pruebas:** 26/26 PASS. Las 4 nuevas son `candidato_rodeado_de_copa`, `mayoria_tenue_no_adecuada`, `pavimento_iluminado_no_excluido` y `sombra_de_copa`; además, `ui_paneles` ahora revisa los colores del panel 5. Con el código anterior, el pavimento sintético quedaba excluido al 70.3 % y la escena con mayoría tenue salía ADECUADA.
- **Pendiente:**
  - En Img04, el top-hat sigue tomando parches grandes de pavimento iluminado como luminarias.
  - La plaza derecha de Img04 sale tenue con los umbrales actuales.
  - La luz cálida saturada sigue fuera de la zona transitable automática (arboles: solo 5.6 % transitable).
  - Los umbrales siguen sin calibrarse con verdad de campo.
- **Manual:** en el README cambiaron la descripción del panel 5, el número de columnas (30) y el criterio de «adecuada». La copia del Paso 12 refleja el manual anterior.

## Paso 14 — Columnas faltantes del CSV, aviso de zona pequeña y CSV vigente

- **Columnas que salían vacías:**
  - `diagnostico_ruido`: se cuentan los píxeles extremos (≤ 1 o ≥ 254) que además difieren más de 100 niveles de su mediana 3×3. Con más del 0.5 % se declara sal y pimienta y se aplica mediana 5×5 a L antes del Gaussiano. A diferencia de la v1, el cielo negro y las lámparas saturadas no cuentan como ruido.
  - `glcm_contraste` y `glcm_homogeneidad`: misma definición que la v1 (16 niveles, d = 1, 0°, simétrica), ahora sobre la zona transitable evaluable. Si no hay zona, quedan vacías. No son comparables con los valores de la v1, que se medían sobre la máscara de Otsu.
- **Aviso de zona pequeña:** con menos del 10 % de la imagen como zona evaluable se agrega `zona_transitable_pequena_dibuja_ROI` (visible en la interfaz y en el lote). No cambia el estado. Los umbrales de decisión siguen sin calibrar.
- **CSV:** `resultados/resultados.csv` se regeneró; el anterior tenía 29 columnas y el lote lo rechazaba.
- **Resultado:** estados y métricas sin cambios en arboles (PARCIAL, con aviso), edificio (FALLA) y rail (FALLA). Ninguna de las tres activa el filtro de mediana.
- **Pruebas:** 28/28 PASS (nuevas: `ruido_sal_pimienta` y `glcm`).
- **Nombres de las fotos:** `imagenes/` usa los nombres originales `Eq5_Img01` a `Eq5_Img06`. En las secciones anteriores y en `evidencia/`, `edificio` es `Eq5_Img01`, `arboles` es `Eq5_Img02` y `rail` es `Eq5_Img03`. El lote reproduce las cifras «después» de `comparacion_antes_despues.csv`.
