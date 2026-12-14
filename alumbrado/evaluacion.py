"""Metricas de falla sobre la zona transitable, decision de estado y mapa de riesgo."""
import cv2
import numpy as np

from .config import PipelineConfig


PESO_TENUE_RIESGO = 0.55


def calcular_metricas_falla(
    transitable: np.ndarray,
    niveles: np.ndarray,
    l_suavizado: np.ndarray,
    candidatos: np.ndarray,
    cfg: PipelineConfig,
) -> dict:
    """Calcula cobertura, huecos, espaciamiento y uniformidad sobre transitables."""
    vacio = {
        "porcentaje_zona_transitable": 0.0,
        "porcentaje_area_oscura_transitable": 0.0,
        "porcentaje_area_tenue_transitable": 0.0,
        "huecos_oscuro_num": 0,
        "hueco_oscuro_max_px": 0,
        "huecos_oscuro_num_bruto": 0,
        "hueco_oscuro_max_px_bruto": 0,
        "hueco_oscuro_max_pct_transitable": 0.0,
        "uniformidad_ventanas": 0.0,
        "distancia_max_luminaria_px": 0.0,
        "espaciamiento_promedio_luminarias": 0.0,
        "coeficiente_variacion_luminancia": 0.0,
        "indice_riesgo": 0.0,
    }
    if transitable is None or transitable.size == 0:
        return vacio
    area_transitable = int(np.count_nonzero(transitable))
    area_imagen = int(transitable.size)
    if area_transitable == 0:
        vacio["porcentaje_zona_transitable"] = 0.0
        return vacio

    mascara_t = transitable > 0
    oscuro = (niveles == 0) & mascara_t
    tenue = (niveles == 1) & mascara_t
    pct_transitable = 100.0 * area_transitable / area_imagen
    pct_oscuro = 100.0 * np.count_nonzero(oscuro) / area_transitable
    pct_tenue = 100.0 * np.count_nonzero(tenue) / area_transitable

    oscuro_uint = oscuro.astype(np.uint8) * 255
    num_labels_bruto, _, stats_bruto, _ = cv2.connectedComponentsWithStats(oscuro_uint, connectivity=8)
    huecos_brutos = [
        int(stats_bruto[i, cv2.CC_STAT_AREA])
        for i in range(1, num_labels_bruto)
    ]

    scale = np.sqrt(float(transitable.shape[0] * transitable.shape[1]) / float(cfg.h0 * cfg.w0))
    area_hueco_min = max(1, int(round(cfg.hueco_area_min_px_ref * scale * scale)))
    cierre = int(max(3, round(cfg.hueco_cierre_base * scale)))
    if cierre % 2 == 0:
        cierre += 1
    cierre_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (cierre, cierre))
    oscuro_cerrado = cv2.morphologyEx(oscuro_uint, cv2.MORPH_CLOSE, cierre_kernel)
    num_labels_filtrados, _, stats_filtradas, _ = cv2.connectedComponentsWithStats(
        oscuro_cerrado,
        connectivity=8,
    )
    huecos_candidatos = [
        int(stats_filtradas[i, cv2.CC_STAT_AREA])
        for i in range(1, num_labels_filtrados)
    ]
    huecos = [area for area in huecos_candidatos if area >= area_hueco_min]
    hueco_max = max(huecos) if huecos else 0
    hueco_max_pct = 100.0 * hueco_max / area_transitable if area_transitable > 0 else 0.0

    centros = []
    if candidatos is not None and candidatos.size:
        num, _, stats_c, centroids = cv2.connectedComponentsWithStats(
            np.where(candidatos > 0, 255, 0).astype(np.uint8),
            connectivity=8,
        )
        centros = [
            (float(centroids[i, 0]), float(centroids[i, 1]))
            for i in range(1, num)
            if stats_c[i, cv2.CC_STAT_AREA] > 0
        ]
    if len(centros) >= 2:
        distancias = []
        for i, punto in enumerate(centros):
            vecinos = [
                np.hypot(punto[0] - otro[0], punto[1] - otro[1])
                for j, otro in enumerate(centros)
                if i != j
            ]
            if vecinos:
                distancias.append(min(vecinos))
        espaciamiento = float(np.mean(distancias)) if distancias else 0.0
    else:
        espaciamiento = 0.0

    ventana = int(max(8, round(cfg.uniforme_ventana_px_ref * scale)))
    if ventana % 2 == 0:
        ventana += 1
    fracciones_locales = []
    for y in range(0, transitable.shape[0], ventana):
        for x in range(0, transitable.shape[1], ventana):
            y2 = min(transitable.shape[0], y + ventana)
            x2 = min(transitable.shape[1], x + ventana)
            sub_t = transitable[y:y2, x:x2] > 0
            if np.any(sub_t):
                sub_o = oscuro[y:y2, x:x2] & sub_t
                fracciones_locales.append(
                    100.0 * np.count_nonzero(sub_o) / float(np.count_nonzero(sub_t))
                )
    uniformidad_ventanas = (
        float(np.mean(fracciones_locales)) if fracciones_locales else 0.0
    )

    if centros:
        luz = np.zeros_like(transitable, dtype=np.uint8)
        for px, py in centros:
            cv2.circle(luz, (int(round(px)), int(round(py))), 1, 255, -1)
        distancia = cv2.distanceTransform(
            np.where(luz > 0, 0, 1).astype(np.uint8),
            cv2.DIST_L2,
            3,
        )
        valores_distancia = distancia[mascara_t]
        distancia_maxima = float(valores_distancia.max()) if valores_distancia.size else 0.0
    else:
        distancia_maxima = 0.0

    valores = l_suavizado[mascara_t].astype(np.float32)
    media = float(valores.mean()) if valores.size else 0.0
    desviacion = float(valores.std()) if valores.size else 0.0
    cv = (100.0 * desviacion / media) if media > 0 else 0.0

    return {
        "porcentaje_zona_transitable": round(pct_transitable, 4),
        "porcentaje_area_oscura_transitable": round(pct_oscuro, 4),
        "porcentaje_area_tenue_transitable": round(pct_tenue, 4),
        "huecos_oscuro_num": len(huecos),
        "hueco_oscuro_max_px": hueco_max,
        "huecos_oscuro_num_bruto": len(huecos_brutos),
        "hueco_oscuro_max_px_bruto": max(huecos_brutos) if huecos_brutos else 0,
        "hueco_oscuro_max_pct_transitable": round(hueco_max_pct, 4),
        "uniformidad_ventanas": round(uniformidad_ventanas, 4),
        "distancia_max_luminaria_px": round(distancia_maxima, 4),
        "espaciamiento_promedio_luminarias": round(espaciamiento, 4),
        "coeficiente_variacion_luminancia": round(cv, 4),
        # Mismo peso que el mapa de riesgo: oscuro = 1, tenue = 0.55 (0-100).
        "indice_riesgo": round(pct_oscuro + PESO_TENUE_RIESGO * pct_tenue, 4),
    }


def calcular_glcm(gris: np.ndarray, mascara: np.ndarray, niveles: int = 16):
    """Contraste y homogeneidad GLCM (d=1, 0 grados, simetrica) dentro de la mascara.

    Devuelve (None, None) si no hay ningun par de pixeles vecinos en la mascara.
    """
    if gris is None or mascara is None or gris.size == 0 or mascara.shape != gris.shape:
        return None, None
    pares = (mascara[:, :-1] > 0) & (mascara[:, 1:] > 0)
    if not np.any(pares):
        return None, None
    q = np.clip(gris.astype(np.int32) * niveles // 256, 0, niveles - 1)
    codigos = q[:, :-1][pares] * niveles + q[:, 1:][pares]
    glcm = np.bincount(codigos, minlength=niveles * niveles).reshape(niveles, niveles).astype(np.float64)
    glcm += glcm.T
    p = glcm / glcm.sum()
    i, j = np.indices(p.shape)
    contraste = float(np.sum(p * (i - j) ** 2))
    homogeneidad = float(np.sum(p / (1.0 + np.abs(i - j))))
    return round(contraste, 4), round(homogeneidad, 4)


def decidir_estado(
    metricas: dict,
    candidatos_num: int,
    cfg: PipelineConfig,
) -> str:
    pct_oscuro = float(metricas["porcentaje_area_oscura_transitable"])
    cv = float(metricas["coeficiente_variacion_luminancia"])
    pct_transitable = float(metricas["porcentaje_zona_transitable"])
    hueco_max = int(metricas["hueco_oscuro_max_px"])
    hueco_pct = (
        100.0 * hueco_max / metricas["_area_transitable"]
        if metricas.get("_area_transitable", 0) > 0 else 0.0
    )
    uniformidad_ventanas = float(metricas.get("uniformidad_ventanas", 0.0))
    distancia_max = float(metricas.get("distancia_max_luminaria_px", 0.0))
    # Oscuro + 0.55 * tenue: sin esto, una zona mayormente tenue pasaba como adecuada.
    indice_riesgo = float(metricas.get("indice_riesgo", pct_oscuro))
    if pct_transitable <= 0:
        return "INDETERMINADO"
    if candidatos_num == 0 and pct_oscuro >= cfg.cobertura_oscura_parcial_pct:
        return "FALLA_ALUMBRADO_DETECTADA"
    if (
        pct_oscuro <= cfg.cobertura_oscura_adecuada_pct
        and indice_riesgo <= cfg.indice_riesgo_adecuado_max
        and candidatos_num >= 3
        and uniformidad_ventanas <= cfg.uniforme_ventana_oscuro_pct
        and distancia_max <= cfg.distancia_max_luminaria_px
    ):
        return "ILUMINACION_ADECUADA"
    if (
        pct_oscuro <= cfg.cobertura_oscura_parcial_pct
        and indice_riesgo <= cfg.indice_riesgo_parcial_max
        and (
            cv <= cfg.cv_parcial
            or uniformidad_ventanas <= cfg.uniforme_ventana_oscuro_pct
        )
    ):
        if hueco_pct <= cfg.hueco_max_pct:
            return "ILUMINACION_PARCIAL"
    return "FALLA_ALUMBRADO_DETECTADA"


def crear_mapa_riesgo(
    original: np.ndarray,
    l_suavizado: np.ndarray,
    transitable: np.ndarray,
    exclusion: np.ndarray,
    niveles: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Crea mapa de riesgo rojo solo dentro de transitables no excluidas."""
    if original is None or original.size == 0:
        vacia = np.zeros((0, 0), dtype=np.uint8)
        return vacia, vacia
    oscuro = (niveles == 0).astype(np.float32)
    tenue = (niveles == 1).astype(np.float32)
    zona = (transitable > 0) & (exclusion == 0)
    zona_float = zona.astype(np.float32)
    riesgo = np.clip((oscuro + PESO_TENUE_RIESGO * tenue) * zona_float, 0.0, 1.0)
    riesgo8 = np.clip(riesgo * 255.0, 0, 255).astype(np.uint8)
    heat = cv2.applyColorMap(riesgo8, cv2.COLORMAP_INFERNO)
    superpuesto = cv2.addWeighted(original, 0.75, heat, 0.25, 0)
    superpuesto[~zona] = original[~zona]
    return superpuesto, riesgo8
