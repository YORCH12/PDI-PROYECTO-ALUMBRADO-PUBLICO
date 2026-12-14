# Auditoría, reorganización y optimización — 9 de diciembre de 2026

Respaldo completo previo a los cambios: `../PROYECTO_respaldo_antes_reorganizar_2026-12-09.tar.gz`, en la carpeta del curso. Contiene todo lo que se eliminó.

## 1. Resumen

| Aspecto | Antes | Ahora |
|---|---|---|
| Estructura | Scripts sueltos en la raíz, v1 y v2 mezcladas | Paquete `alumbrado/` por etapas, `main.py` delgado, v1 aislada |
| Tiempo por imagen | 13–14 s | **0.1–0.4 s** |
| Interfaz | Fallaba en cada «Procesar»; una sola imagen | Funciona; varias imágenes/carpetas, ROI, resumen, exportación por lote |
| Entorno | Python 3.9 de Apple con Tk 8.5, roto en este macOS | Python 3.14 (Homebrew) con Tk 9.1 |
| UI vs. lote | Resultados distintos por defecto | Mismos valores por defecto y mismo vector CSV |
| Pruebas | 13 | 22, todas PASS |

## 2. Separación de versiones (por fecha de creación)

- **7 dic, v1:** `alumbrado.py` original, fotos y `resultado_*.png`. Quedó en `versiones_anteriores/v1/`.
- **9 dic, v2:** `config.py`, `pipeline.py`, `lote.py` y la UI. El `alumbrado.py` se creó el 7 de diciembre, pero el 9 se modificó para la v2 y arrastraba ~300 líneas de la v1 sin usar. Su código ahora vive en el paquete `alumbrado/`.

## 3. Cómo se verificó

1. **Reorganización sin cambios de resultado.** Antes de mover nada se guardaron las métricas y el hash de las 32 imágenes intermedias de cada una de las 4 fotos. Tras dividir el código en módulos, el resultado fue idéntico.
2. **Otsu optimizado.** Se comparó contra la implementación original en las 4 fotos reales y en histogramas sintéticos: mismos umbrales.
   - Única diferencia: en histogramas con bins vacíos pueden empatar dos cortes que producen exactamente las mismas clases. El original desempataba por ruido de redondeo y el nuevo elige el primero.
   - Velocidad: 0.015 s contra ~13 s.
3. **Cambio de entorno.** El CSV del lote es idéntico byte a byte entre Python 3.9 y 3.14.
4. **Interfaz real.** Con Tk 9.1 se ejecutó el flujo completo sobre la ventana real: agregar carpeta e imagen, archivo inexistente, ROI por clics, diagnosticar todas, resumen, exportar CSV y mapas, restaurar, quitar y limpiar. Solo se sustituyeron los cuadros de diálogo.
5. **v1 archivada.** Reproduce exactamente `baseline_v1.csv`.

## 4. Resultados al 9 de diciembre (`python main.py lote`)

> Cifras históricas. Los resultados vigentes están en `resultados/resultados.csv`: arboles PARCIAL, edificio FALLA y rail FALLA (ver pasos 13 y 14 de la bitácora).

| Foto | Luminarias (válidas / top-hat) | Transitable | Oscuro | Índice de riesgo | Estado | Tiempo |
|---|---:|---:|---:|---:|---|---:|
| arboles | 121 / 167 | 5.47 % | 5.28 % | 30.46 | ADECUADA | 0.3 s |
| edificio | 114 / 120 | 24.18 % | 15.56 % | 23.79 | FALLA | 0.2 s |
| rail | 75 / 98 | 27.39 % | 14.69 % | 29.68 | FALLA | 0.1 s |

## 5. Errores corregidos

| # | Error | Corrección |
|---|---|---|
| 1 | **UI:** el histograma recibía los 307 200 píxeles; la UI mostraba un error en cada «Procesar» | Histograma de 256 bins |
| 2 | **UI:** el Tk 8.5 del Python de Apple destruía la ventana en este macOS | Nuevo `venv` con Python 3.14 / Tk 9.1 |
| 3 | **Otsu:** búsqueda exhaustiva en Python sobre 2.7 M tripletas, ~13 s | Sumas acumuladas + vectorización NumPy, mismo resultado |
| 4 | **Luminarias:** brillos sobre vegetación o techos excluidos contaban como luminarias y reducían la distancia máxima | `separar_candidatos_por_exclusion()`: se descartan si su centroide cae en exclusión |
| 5 | **RGBA:** `rgb[:, :, ::-1]` invertía rojo y azul (OpenCV ya entrega BGRA) | Sin inversión |
| 6 | Imagen menor que `min_lado` (p. ej. 1×1) → ILUMINACION_PARCIAL | INDETERMINADO |
| 7 | **CSV:** `nivel_riesgo` era una copia del % oscuro | Índice oscuro + 0.55·tenue, el mismo peso que el mapa de riesgo |
| 8 | **CSV:** `porcentaje_area_iluminada` guardaba el % oscuro (invertido); perímetro, circularidad y GLCM con 0.0 falsos | Se calculan o quedan vacíos |
| 9 | **UI vs. lote:** área mínima 100 en la UI y 20 en la config; vectores armados por separado | Valores de `PipelineConfig` y un solo `construir_vector()` |
| 10 | **Lote:** re-procesaba sus propios PNG y no validaba el encabezado del CSV | Ignora `*_resultado` / `resultado_*` y rechaza encabezados ajenos |
| 11 | **UI:** PARCIAL e INDETERMINADO se mostraban como «FALLA» | Texto y color para los 4 estados |

## 6. Eliminado por no usarse

- **Detectores «máximos locales» y «adaptativo»**, con sus métricas de unión e intersección. Solo servían para la comparación de diseño ya concluida (ver bitácora); el detector oficial es top-hat.
- **11 parámetros de `PipelineConfig` sin uso:** `fondo_kernel`, `gamma_visual`, `nivel_oscuro`, `nivel_tenue`, `techo_area_min_px_ref`, `transitable_area_min_px_ref`, `cv_adecuada`, `distancia_luminarias_px`, `maximos_kernel_base`, `adaptativo_block_base` y `adaptativo_c`. También el código muerto de gamma y un conteo de componentes que no se usaba.
- **`ResultadoPipeline.mascaras`**, que siempre estaba vacío, y las claves engañosas `binaria_top_hat` y `candidatos` (que apuntaba al detector adaptativo).
- **Carpetas y archivos:**
  - `auditoria/`: auditoría previa, con cifras y rutas obsoletas.
  - `versiones_anteriores/v2_monolitico/`.
  - Los scripts generadores de `evidencia/`, que reproducían estados viejos del pipeline. Las imágenes y los CSV de evidencia se conservan.
  - `resultados/anteriores/` y `comparacion_v1_v2.csv`, una comparación heterogénea.
  - El `venv` de Python 3.9 y las carpetas vacías.

## 7. Pendiente

1. **Calibración con verdad de campo.** `arboles` sale ADECUADA con solo 5.47 % de zona transitable, porque la exclusión quita el 47 % de la imagen. Para corregirlo se necesitan fotos etiquetadas (calle real y luminarias reales). Mientras tanto, la ROI de la interfaz permite fijar la calle a mano.
2. **Exclusión.** El umbral de exclusión (1.35) pesa más en el estado que los propios umbrales de decisión.
3. ~~**Columnas sin cálculo en v2:** `diagnostico_ruido` y GLCM.~~ Resuelto (paso 14 de la bitácora).
