# Prompt maestro 1 — Construcción del pipeline

> **Reconstruido.** El prompt original no se conservó. Este texto resume los requisitos documentados en el reporte técnico del equipo («prompt estructurado bajo restricciones estrictas de Visión Artificial Clásica») y en la bitácora.

---

Actúa como especialista en Procesamiento Digital de Imágenes. Construye en Python un sistema que analice fotografías nocturnas urbanas y diagnostique el estado del alumbrado público.

**Restricciones**
- Solo visión artificial clásica: prohibido Deep Learning.
- Usa únicamente OpenCV, NumPy y Matplotlib. La GLCM se calcula en NumPy puro, sin scikit-image.

**Pipeline**
1. Convierte a CIELAB y usa el canal L como luminancia; normaliza el fondo con un cierre morfológico elíptico de 35×35.
2. Diagnostica el ruido con el histograma: con más de 1.5 % de píxeles en los extremos aplica mediana 5×5; si no, Gaussiano 5×5.
3. Binariza con Otsu y limpia con apertura elíptica (3 a 21 px).
4. Etiqueta componentes conexas (8 vecinos, área mínima de 100 px).
5. Calcula contraste y homogeneidad GLCM (d = 1, θ = 0°, 16 niveles).
6. Filtra por circularidad y relación de aspecto (0.2 a 5.0).
7. Separa luminarias fusionadas con Watershed controlado por marcadores (transformada de distancia L2).

**Salida**
- Dictamen: ILUMINACION_ADECUADA (3 o más luminarias válidas) o FALLA_ALUMBRADO_DETECTADA.
- Vector de 14 características por imagen en CSV.
- Interfaz gráfica para cargar imágenes, ajustar parámetros, ver cada etapa y exportar.
- Maneja casos límite (imagen sin objetos, rutas con acentos) sin errores.
