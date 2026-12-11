"""Deteccion de luminarias (white top-hat), embudo de filtros de forma y watershed.

En la fase de diseno se compararon top-hat, maximos locales y umbral adaptativo
(ver docs/BITACORA_IMPLEMENTACION.md); se conservo top-hat como detector oficial.
"""
from typing import Optional

import cv2
import numpy as np

from .config import PipelineConfig


def excentricidad_desde_momentos(contorno: np.ndarray) -> float:
    momentos = cv2.moments(contorno)
    mu20 = float(momentos.get("mu20", 0.0))
    mu11 = float(momentos.get("mu11", 0.0))
    mu02 = float(momentos.get("mu02", 0.0))
    suma = mu20 + mu02
    if suma <= 0:
        return 1.0
    diferencia = mu20 - mu02
    lambda_mayor = 0.5 * (suma + np.sqrt(diferencia * diferencia + 4.0 * mu11 * mu11))
    lambda_menor = 0.5 * (suma - np.sqrt(diferencia * diferencia + 4.0 * mu11 * mu11))
    if lambda_mayor <= 0:
        return 1.0
    razon = max(0.0, lambda_menor / lambda_mayor)
    return float(np.sqrt(max(0.0, 1.0 - razon)))


def _odd_scaled(base: int, scale: float, minimum: int, maximum: int) -> int:
    value = int(np.clip(round(base * scale), minimum, maximum))
    if value % 2 == 0:
        value += 1 if value < maximum else -1
    return max(3, value)


def crear_respuesta_detector(
    l_suavizado: np.ndarray,
    cfg: PipelineConfig,
    metodo: str = "top_hat",
) -> tuple[np.ndarray, np.ndarray, float, str, dict]:
    """Devuelve respuesta uint8, máscara cruda y trazas del umbral aplicado."""
    if l_suavizado is None or l_suavizado.size == 0:
        empty = np.zeros((0, 0), dtype=np.uint8)
        return empty, empty, 0.0, "imagen_vacia", {}

    alto, ancho = l_suavizado.shape[:2]
    scale = np.sqrt(float(alto * ancho) / float(cfg.h0 * cfg.w0))
    apertura_size = _odd_scaled(cfg.apertura, scale, cfg.apertura_min, cfg.apertura_max)
    if metodo == "top_hat":
        # A kernel cercano a 5 px eliminaba casi todo el halo tras volver a umbralizarlo.
        kernel_size = _odd_scaled(cfg.top_hat_kernel_base, scale, 25, 61)
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kernel_size, kernel_size))
        opened = cv2.morphologyEx(l_suavizado, cv2.MORPH_OPEN, kernel)
        response = cv2.subtract(l_suavizado, opened).astype(np.uint8)
        threshold, _ = cv2.threshold(response, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        threshold_method = "Otsu sobre white top-hat uint8"
        if threshold <= 0:
            threshold = 0.0
            threshold_method = "respuesta positiva directa; Otsu devolvio 0"
        binary = np.where(response > 0 if threshold == 0 else response > threshold, 255, 0).astype(np.uint8)
        metadata = {"kernel_detector": kernel_size, "kernel_apertura": apertura_size}
    else:
        raise ValueError("Metodo de deteccion desconocido: " + metodo)

    metadata.update({
        "respuesta_min": int(response.min()) if response.size else 0,
        "respuesta_max": int(response.max()) if response.size else 0,
        "pasan_umbral_px": int(np.count_nonzero(binary)),
        "escala": float(scale),
    })
    return response.astype(np.uint8), binary.astype(np.uint8), float(threshold), threshold_method, metadata


def _count_components(mask: np.ndarray) -> int:
    if mask is None or mask.size == 0 or not np.any(mask):
        return 0
    return int(cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)[0] - 1)


def filtrar_candidatos(
    mascara: np.ndarray,
    l_suavizado: np.ndarray,
    cfg: PipelineConfig,
    respuesta_prominencia: Optional[np.ndarray] = None,
) -> tuple[np.ndarray, list, list, dict]:
    """Filtro secuencial compartido y contadores de embudo para comparación."""
    if mascara is None or mascara.size == 0:
        vacia = np.zeros((0, 0), dtype=np.uint8)
        return vacia, [], [], {
            "componentes_brutos": 0, "tras_apertura": 0, "tras_area_min_max": 0,
            "tras_circularidad": 0, "tras_excentricidad": 0, "tras_contraste_local": 0,
            "dudosos_borde": 0, "finales": 0,
        }

    alto, ancho = mascara.shape[:2]
    scale = np.sqrt(float(alto * ancho) / float(cfg.h0 * cfg.w0))
    apertura_size = _odd_scaled(cfg.apertura, scale, cfg.apertura_min, cfg.apertura_max)
    apertura_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (apertura_size, apertura_size))
    raw = np.where(mascara > 0, 255, 0).astype(np.uint8)
    apertura = cv2.morphologyEx(raw, cv2.MORPH_OPEN, apertura_kernel)
    funnel = {
        "componentes_brutos": _count_components(raw),
        "tras_apertura": _count_components(apertura),
        "tras_area_min_max": 0,
        "tras_circularidad": 0,
        "tras_excentricidad": 0,
        "tras_contraste_local": 0,
        "tras_prominencia": 0,
        "dudosos_borde": 0,
        "finales": 0,
        "apertura_kernel": apertura_size,
        "area_min_px": max(1, int(round(cfg.area_min_px_ref * scale * scale))),
        "area_max_px": max(1, int(round(cfg.area_max_pct * alto * ancho / 100.0))),
    }

    num_labels, etiquetas, stats, centroides = cv2.connectedComponentsWithStats(apertura, connectivity=8)
    area_min = funnel["area_min_px"]
    area_max = max(area_min, funnel["area_max_px"])
    vecinos_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (21, 21))

    resultados = []
    for label in range(1, num_labels):
        area = int(stats[label, cv2.CC_STAT_AREA])
        if area < area_min or area > area_max:
            continue
        componente = np.where(etiquetas == label, 255, 0).astype(np.uint8)
        contornos, _ = cv2.findContours(componente, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contornos:
            continue
        contorno = max(contornos, key=cv2.contourArea)
        perimetro = float(cv2.arcLength(contorno, True))
        if perimetro <= 0:
            continue
        area_contorno = float(cv2.contourArea(contorno))
        circularidad = float(4.0 * np.pi * area_contorno / (perimetro * perimetro))
        excentricidad = excentricidad_desde_momentos(contorno)
        x = int(stats[label, cv2.CC_STAT_LEFT])
        y = int(stats[label, cv2.CC_STAT_TOP])
        w = int(stats[label, cv2.CC_STAT_WIDTH])
        h = int(stats[label, cv2.CC_STAT_HEIGHT])
        toca_borde = x == 0 or y == 0 or x + w >= ancho or y + h >= alto

        regiones_vecinas = cv2.dilate(componente, vecinos_kernel) > 0
        regiones_vecinas &= componente == 0
        lum_objeto = float(l_suavizado[componente > 0].mean())
        lum_vecino = float(l_suavizado[regiones_vecinas].mean()) if np.any(regiones_vecinas) else lum_objeto
        contraste = lum_objeto - lum_vecino
        if respuesta_prominencia is not None and respuesta_prominencia.size == componente.size:
            prominencia = float(respuesta_prominencia[componente > 0].mean())
        else:
            prominencia = contraste
        resultados.append({
            "etiqueta": label,
            "area": area,
            "bbox": (x, y, w, h),
            "centroide": (float(centroides[label, 0]), float(centroides[label, 1])),
            "circularidad": round(circularidad, 4),
            "excentricidad": round(excentricidad, 4),
            "contraste_local": round(contraste, 4),
            "prominencia": round(prominencia, 4),
            "toca_borde": toca_borde,
            "perimetro": perimetro,
        })

    funnel["tras_area_min_max"] = len(resultados)
    tras_circularidad = [c for c in resultados if c["circularidad"] >= cfg.circularidad_min]
    funnel["tras_circularidad"] = len(tras_circularidad)
    tras_excentricidad = [c for c in tras_circularidad if c["excentricidad"] <= cfg.excentricidad_max]
    funnel["tras_excentricidad"] = len(tras_excentricidad)
    tras_prominencia = [c for c in tras_excentricidad if c["prominencia"] >= cfg.prominencia_minima]
    funnel["tras_prominencia"] = len(tras_prominencia)
    tras_contraste = [c for c in tras_prominencia if c["contraste_local"] >= cfg.contraste_local_min]
    funnel["tras_contraste_local"] = len(tras_contraste)

    dudosos = [c for c in tras_contraste if c["toca_borde"]]
    finales = [c for c in tras_contraste if not c["toca_borde"]]
    funnel["dudosos_borde"] = len(dudosos)
    funnel["finales"] = len(finales)
    salida = np.zeros_like(apertura, dtype=np.uint8)
    for candidato in finales:
        salida[etiquetas == candidato["etiqueta"]] = 255
    return salida, finales, dudosos, funnel


def detectar_luminarias(
    l_suavizado: np.ndarray,
    cfg: PipelineConfig,
    metodo: str = "top_hat",
) -> tuple[np.ndarray, np.ndarray, list, list, dict]:
    """Responde, umbraliza y aplica el mismo embudo a cualquier detector."""
    respuesta, binaria, threshold, threshold_method, metadata = crear_respuesta_detector(
        l_suavizado, cfg, metodo
    )
    filtrada, candidatos, dudosos, funnel = filtrar_candidatos(
        binaria, l_suavizado, cfg, respuesta_prominencia=respuesta
    )
    metadata.update(funnel)
    metadata["umbral"] = threshold
    metadata["metodo_umbral"] = threshold_method
    metadata["componentes_antes_filtros"] = _count_components(binaria)
    return respuesta, filtrada, candidatos, dudosos, metadata


def refinar_candidatos_watershed(
    bgr: np.ndarray,
    candidatos: np.ndarray,
    activo: bool = True,
) -> tuple[np.ndarray, np.ndarray, int]:
    """Separa candidatos fusionados; no sustituye el conteo oficial."""
    vacia = np.zeros((0, 0), dtype=np.uint8)
    if bgr is None or bgr.size == 0 or candidatos is None or candidatos.size == 0:
        return vacia, vacia, 0
    if not activo:
        return candidatos.copy(), np.zeros_like(candidatos, dtype=np.uint8), 0

    mascara = np.where(candidatos > 0, 255, 0).astype(np.uint8)
    if not np.any(mascara):
        return np.zeros_like(mascara), np.zeros_like(mascara), 0

    kernel = np.ones((3, 3), np.uint8)
    fondo_seguro = cv2.dilate(mascara, kernel, iterations=2)
    distancia = cv2.distanceTransform(mascara, cv2.DIST_L2, 5)
    if float(distancia.max()) <= 0:
        return mascara.copy(), np.zeros_like(mascara, dtype=np.uint8), 0
    _, primer_plano = cv2.threshold(
        distancia,
        0.45 * float(distancia.max()),
        255,
        cv2.THRESH_BINARY,
    )
    primer_plano = np.asarray(primer_plano, dtype=np.uint8)
    kernel_maximo = cv2.getStructuringElement(
        cv2.MORPH_ELLIPSE,
        (15, 15),
    )
    distancia_dilatada = cv2.dilate(distancia, kernel_maximo)
    semillas = (
        (distancia_dilatada <= distancia + 1e-6)
        & (primer_plano > 0)
    ).astype(np.uint8) * 255
    primer_plano = semillas
    desconocido = cv2.subtract(fondo_seguro, primer_plano)
    cantidad_semillas, marcadores = cv2.connectedComponents(primer_plano)
    marcadores = marcadores.astype(np.int32) + 1
    marcadores[desconocido == 255] = 0

    resultado = bgr.copy()
    etiquetas = cv2.watershed(resultado, marcadores)
    resultado[etiquetas == -1] = [0, 0, 255]
    regiones = np.where((etiquetas > 1), 255, 0).astype(np.uint8)
    cantidad = max(0, int(cantidad_semillas - 1))
    return regiones, resultado, cantidad


def _en_exclusion(exclusion: np.ndarray, x: float, y: float) -> bool:
    alto, ancho = exclusion.shape[:2]
    col = int(np.clip(round(x), 0, ancho - 1))
    fila = int(np.clip(round(y), 0, alto - 1))
    return bool(exclusion[fila, col] > 0)


def _fraccion_anillo_excluido(
    etiquetas: np.ndarray,
    stats: np.ndarray,
    etiqueta: int,
    exclusion: np.ndarray,
    radio: int,
) -> float:
    """Fraccion del anillo de `radio` px alrededor del componente que cae en exclusion."""
    x, y, w, h = (int(v) for v in stats[etiqueta, :4])
    alto, ancho = etiquetas.shape[:2]
    x0, y0 = max(0, x - radio - 1), max(0, y - radio - 1)
    x1, y1 = min(ancho, x + w + radio + 1), min(alto, y + h + radio + 1)
    blob = (etiquetas[y0:y1, x0:x1] == etiqueta).astype(np.uint8)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * radio + 1, 2 * radio + 1))
    anillo = (cv2.dilate(blob, kernel) > 0) & (blob == 0)
    total = int(np.count_nonzero(anillo))
    if total == 0:
        return 0.0
    return float(np.count_nonzero(anillo & (exclusion[y0:y1, x0:x1] > 0))) / total


def separar_candidatos_por_exclusion(
    mascara: np.ndarray,
    candidatos: list,
    exclusion: np.ndarray,
    anillo_px: int = 0,
    anillo_fraccion_max: float = 1.0,
) -> tuple[np.ndarray, list, np.ndarray]:
    """Descarta candidatos sobre vegetacion/techos excluidos.

    Un candidato se descarta si su centroide cae en la exclusion o, con
    `anillo_px` > 0, si al menos `anillo_fraccion_max` de su contorno inmediato
    es exclusion: un brillo rodeado de copa es follaje o suelo iluminado visto
    entre las hojas, no la cabeza de una luminaria.

    Devuelve (mascara_validos, lista_validos, mascara_descartados).
    """
    if mascara is None or mascara.size == 0 or exclusion is None or exclusion.size == 0:
        vacia = np.zeros_like(mascara) if mascara is not None else np.zeros((0, 0), np.uint8)
        return vacia, list(candidatos or []), vacia
    binaria = np.where(mascara > 0, 255, 0).astype(np.uint8)
    num, etiquetas, stats, centroides = cv2.connectedComponentsWithStats(binaria, connectivity=8)

    def descartar(etiqueta: int) -> bool:
        if _en_exclusion(exclusion, centroides[etiqueta, 0], centroides[etiqueta, 1]):
            return True
        return anillo_px > 0 and _fraccion_anillo_excluido(
            etiquetas, stats, etiqueta, exclusion, anillo_px
        ) >= anillo_fraccion_max

    conservar = [etiqueta for etiqueta in range(1, num) if not descartar(etiqueta)]
    validos = np.where(np.isin(etiquetas, conservar), 255, 0).astype(np.uint8)
    descartados = np.where((binaria > 0) & (validos == 0), 255, 0).astype(np.uint8)

    # La lista de candidatos se empata con el componente de centroide mas cercano.
    conservar_set = set(conservar)
    lista = []
    for c in candidatos or []:
        cx, cy = c.get("centroide", (0.0, 0.0))
        if num <= 1:
            if not _en_exclusion(exclusion, cx, cy):
                lista.append(c)
            continue
        distancias = np.hypot(centroides[1:, 0] - cx, centroides[1:, 1] - cy)
        if int(np.argmin(distancias)) + 1 in conservar_set:
            lista.append(c)
    return validos, lista, descartados
