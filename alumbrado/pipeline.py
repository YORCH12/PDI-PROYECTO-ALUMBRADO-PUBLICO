"""Orquestador: ejecuta todas las etapas sobre una imagen y devuelve ResultadoPipeline."""
import time
from dataclasses import dataclass, field
from typing import Dict, Optional

import numpy as np

from .config import PipelineConfig
from .deteccion import (
    detectar_luminarias,
    refinar_candidatos_watershed,
    separar_candidatos_por_exclusion,
)
from .evaluacion import (
    calcular_glcm,
    calcular_metricas_falla,
    crear_mapa_riesgo,
    decidir_estado,
)
from .io_imagen import leer_imagen, preparar_imagen
from .luminancia import (
    calcular_luminancia_absoluta,
    cuantizar_luminancia,
    diagnosticar_ruido,
)
from .zonas import (
    calcular_mascara_exclusion,
    calcular_mascara_transitable,
    calcular_sombra_oclusion,
)

__all__ = ["ResultadoPipeline", "procesar_imagen", "leer_imagen", "preparar_imagen"]


@dataclass
class ResultadoPipeline:
    nombre: str
    estado: str
    advertencias: list
    bgr_original: np.ndarray
    imagenes_intermedias: Dict[str, np.ndarray] = field(default_factory=dict)
    metricas: Dict[str, object] = field(default_factory=dict)
    tiempos: Dict[str, float] = field(default_factory=dict)
    factor_escala: float = 1.0
    roi: Optional[np.ndarray] = None


def procesar_imagen(
    img_bgr: np.ndarray,
    nombre: str,
    cfg: PipelineConfig,
    roi: Optional[np.ndarray] = None,
) -> ResultadoPipeline:
    """Ejecuta el pipeline completo.

    `roi` es un poligono Nx2 (x, y) en coordenadas de la imagen *preparada*
    (tras limitarla a cfg.max_lado); si se da, sustituye a la zona transitable
    automatica.
    """
    inicio = time.perf_counter()
    tiempos = {}
    bgr, factor, advertencias = preparar_imagen(img_bgr, cfg)
    if bgr is None:
        return ResultadoPipeline(
            nombre=nombre,
            estado="INDETERMINADO",
            advertencias=advertencias,
            bgr_original=np.zeros((0, 0, 3), dtype=np.uint8),
            metricas={"factor_escala": factor},
            tiempos={"total": time.perf_counter() - inicio},
            factor_escala=factor,
        )

    # 1. Luminancia y niveles de luz.
    t0 = time.perf_counter()
    hay_impulsos, fraccion_impulsos = diagnosticar_ruido(bgr, cfg)
    l_original, l_suavizado, mapa_calor, sigma_real = calcular_luminancia_absoluta(
        bgr, cfg, mediana=hay_impulsos
    )
    niveles, umbrales, detalles_niveles = cuantizar_luminancia(l_suavizado, cfg)
    tiempos["luminancia"] = time.perf_counter() - t0

    # 2. Zonas: exclusion natural y zona transitable (automatica o ROI).
    t0 = time.perf_counter()
    exclusion, vegetacion, techo, _, detalle_exclusion = calcular_mascara_exclusion(
        bgr, l_suavizado, cfg
    )
    transitable, transitable_auto = calcular_mascara_transitable(
        bgr, l_suavizado, exclusion, cfg, roi
    )
    # Sombra de copas: transitable, pero su oscuridad no es una falla de alumbrado.
    sombra = calcular_sombra_oclusion(transitable, exclusion, niveles, cfg)
    evaluable = np.where((transitable > 0) & (sombra == 0), 255, 0).astype(np.uint8)
    tiempos["zonas"] = time.perf_counter() - t0

    # 3. Luminarias: top-hat + embudo de forma; se descartan brillos en zonas excluidas.
    t0 = time.perf_counter()
    respuesta_top_hat, mascara_top_hat, candidatos_top_hat, dudosos, detalle_top_hat = (
        detectar_luminarias(l_suavizado, cfg, "top_hat")
    )
    escala = np.sqrt(float(l_suavizado.size) / float(cfg.h0 * cfg.w0))
    mascara_validos, candidatos_validos, mascara_descartados = separar_candidatos_por_exclusion(
        mascara_top_hat, candidatos_top_hat, exclusion,
        anillo_px=max(0, int(round(cfg.candidato_anillo_px_ref * escala))),
        anillo_fraccion_max=cfg.candidato_anillo_excluido_max,
    )
    watershed_mascara, watershed_resultado, watershed_regiones = refinar_candidatos_watershed(
        bgr, mascara_validos, cfg.watershed_activo
    )
    tiempos["deteccion"] = time.perf_counter() - t0

    # 4. Evaluacion de la zona transitable y decision.
    t0 = time.perf_counter()
    metricas_falla = calcular_metricas_falla(evaluable, niveles, l_suavizado, mascara_validos, cfg)
    metricas_falla["_area_transitable"] = int(np.count_nonzero(evaluable))
    if "imagen_menor_que_min_lado" in advertencias:
        estado = "INDETERMINADO"  # demasiado pequena para un diagnostico fiable
    else:
        estado = decidir_estado(metricas_falla, len(candidatos_validos), cfg)
    glcm_contraste, glcm_homogeneidad = calcular_glcm(l_original, evaluable, cfg.glcm_niveles)
    pct_evaluable = 100.0 * np.count_nonzero(evaluable) / float(evaluable.size)
    if pct_evaluable < cfg.transitable_min_aviso_pct:
        advertencias.append("zona_transitable_pequena_dibuja_ROI")
    riesgo, riesgo_mapa = crear_mapa_riesgo(bgr, l_suavizado, evaluable, exclusion, niveles)
    tiempos["evaluacion"] = time.perf_counter() - t0

    porcentaje_excluido = 100.0 * np.count_nonzero(exclusion) / float(exclusion.size)
    area_transitable = np.count_nonzero(transitable)
    porcentaje_sombra = (
        100.0 * np.count_nonzero(sombra) / float(area_transitable) if area_transitable else 0.0
    )
    imagenes = {
        "original": bgr.copy(),
        "l_original": l_original,
        "l_suavizado": l_suavizado,
        "mapa_calor": mapa_calor,
        "niveles": niveles,
        "respuesta_top_hat": respuesta_top_hat,
        "candidatos_top_hat": mascara_top_hat,
        "candidatos": mascara_validos,
        "candidatos_descartados": mascara_descartados,
        "exclusion": exclusion,
        "vegetacion": vegetacion,
        "techo": techo,
        "hough_lineas": detalle_exclusion.get("hough_imagen", np.zeros_like(exclusion)),
        "transitable": transitable,
        "transitable_automatico": transitable_auto,
        "sombra_oclusion": sombra,
        "transitable_evaluable": evaluable,
        "falla_candidata": np.where(
            (niveles == 0) & (evaluable > 0) & (exclusion == 0), 255, 0
        ).astype(np.uint8),
        "mapa_riesgo": riesgo,
        "mapa_riesgo_niveles": riesgo_mapa,
        "watershed_mascara": watershed_mascara,
        "watershed_resultado": watershed_resultado,
    }
    metricas = {
        "factor_escala": factor,
        "sigma_real": sigma_real,
        "diagnostico_ruido": (
            "Sal y pimienta (mediana 5x5 + Gaussiano)" if hay_impulsos
            else "Sin ruido impulsivo (Gaussiano)"
        ),
        "fraccion_impulsos": round(fraccion_impulsos, 6),
        "glcm_contraste": glcm_contraste,
        "glcm_homogeneidad": glcm_homogeneidad,
        "l_min": int(l_original.min()),
        "l_max": int(l_original.max()),
        "umbrales_niveles": umbrales,
        "porcentajes_niveles": detalles_niveles["porcentajes_niveles"],
        "niveles_suma_pct": detalles_niveles["niveles_suma_pct"],
        "umbrales_otsu_crudos": detalles_niveles["umbrales_otsu_crudos"],
        "fuentes_umbrales_finales": detalles_niveles["fuentes_umbrales_finales"],
        "candidatos_top_hat_num": len(candidatos_top_hat),
        "candidatos_validos_num": len(candidatos_validos),
        "candidatos_en_exclusion_num": len(candidatos_top_hat) - len(candidatos_validos),
        "dudosos_borde_num": len(dudosos),
        "deteccion_top_hat": detalle_top_hat,
        "candidatos_validos": candidatos_validos,
        "porcentaje_zonas_excluidas": round(porcentaje_excluido, 4),
        "porcentaje_sombra_oclusion": round(porcentaje_sombra, 4),
        "exclusion_vegetacion_color_pct": round(detalle_exclusion.get("vegetacion_color_pct", 0.0), 4),
        "exclusion_vegetacion_textura_pct": round(detalle_exclusion.get("vegetacion_textura_pct", 0.0), 4),
        "exclusion_techo_homogeneo_pct": round(detalle_exclusion.get("techo_homogeneo_pct", 0.0), 4),
        "exclusion_hough_pct": round(detalle_exclusion.get("hough_pct", 0.0), 4),
        "hough_lineas": int(detalle_exclusion.get("hough_lineas", 0)),
        "watershed_regiones": int(watershed_regiones),
        **metricas_falla,
    }
    tiempos["total"] = time.perf_counter() - inicio

    return ResultadoPipeline(
        nombre=nombre,
        estado=estado,
        advertencias=advertencias,
        bgr_original=bgr,
        imagenes_intermedias=imagenes,
        metricas=metricas,
        tiempos=tiempos,
        factor_escala=factor,
        roi=roi,
    )
