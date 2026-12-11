"""Mascaras de zonas: exclusion natural (vegetacion/techos) y zona transitable (calles/banquetas)."""
import logging
from typing import Optional

import cv2
import numpy as np

from .config import PipelineConfig


logger = logging.getLogger(__name__)


def calcular_mascara_exclusion(
    bgr: np.ndarray,
    l_suavizado: np.ndarray,
    cfg: PipelineConfig,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, dict]:
    """Combina pistas independientes de vegetacion y techos/oscuridad natural."""
    if bgr is None or bgr.size == 0 or l_suavizado is None or l_suavizado.size == 0:
        vacia = np.zeros((0, 0), dtype=np.uint8)
        return vacia, vacia, vacia, vacia, {}

    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    a = lab[:, :, 1]
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    saturacion = hsv[:, :, 1]
    hue = hsv[:, :, 0]

    verde_lab = (a < cfg.verde_lab_a_max).astype(np.float32)
    verde_hsv = (
        (saturacion > cfg.verde_saturacion_min)
        & (hue <= cfg.verde_hue_max)
    ).astype(np.float32)
    relacion_ab = np.clip((128.0 - a.astype(np.float32)) / 128.0, 0.0, 1.0)
    verde_bajo_luz = (
        (saturacion > cfg.verde_saturacion_min)
        & (l_suavizado < 140)
    ).astype(np.float32)
    verde_pista = np.clip(
        cfg.vegetacion_color_peso * (0.50 * verde_lab + 0.50 * verde_hsv)
        + 0.25 * relacion_ab
        + 0.25 * verde_bajo_luz,
        0.0,
        1.0,
    )

    caja = cv2.boxFilter(l_suavizado.astype(np.float32), -1, (11, 11), normalize=True)
    caja_cuadrado = cv2.boxFilter(
        np.square(l_suavizado.astype(np.float32)),
        -1,
        (11, 11),
        normalize=True,
    )
    varianza = np.maximum(caja_cuadrado - np.square(caja), 0.0)
    desviacion = np.sqrt(varianza)
    textura_alta = (desviacion > cfg.verde_variacion_min).astype(np.float32)
    textura_baja_luz = np.clip(textura_alta * ((l_suavizado < 140).astype(np.float32)), 0.0, 1.0)
    vegetacion_score = np.clip(
        0.55 * verde_pista + cfg.textura_peso * textura_baja_luz,
        0.0,
        1.0,
    )

    gris = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    bordes = cv2.Canny(gris, 50, 150)
    lineas = cv2.HoughLinesP(
        bordes,
        1,
        np.pi / 180,
        threshold=max(20, int(round(min(gris.shape) * 0.08))),
        minLineLength=max(20, int(round(min(gris.shape) * 0.12))),
        maxLineGap=max(5, int(round(min(gris.shape) * 0.02))),
    )
    rectilineos = np.zeros_like(gris, dtype=np.uint8)
    if lineas is not None:
        for deteccion in lineas:
            x1, y1, x2, y2 = map(int, np.asarray(deteccion).reshape(-1)[:4])
            cv2.line(rectilineos, (x1, y1), (x2, y2), 255, 2)

    oscuro = (l_suavizado < cfg.techo_oscuridad_max).astype(np.float32)
    homogeneo = (desviacion < cfg.techo_varianza_max).astype(np.float32)
    rectilineo_float = (rectilineos > 0).astype(np.float32)
    techo_score = np.clip(
        0.45 * oscuro + 0.35 * homogeneo + 0.20 * cv2.dilate(rectilineos, np.ones((7, 7), np.uint8)).astype(np.float32) / 255.0,
        0.0,
        1.0,
    )

    combinado = np.clip(
        cfg.vegetacion_peso * vegetacion_score
        + cfg.techo_peso * techo_score,
        0.0,
        2.0,
    )
    vegetacion_binaria = vegetacion_score >= 0.55
    techo_binaria = techo_score >= 0.55
    textura_binaria = textura_alta >= 0.55
    hough_binaria = rectilineos > 0
    k_pistas = (
        vegetacion_binaria.astype(np.uint8)
        + techo_binaria.astype(np.uint8)
        + textura_binaria.astype(np.uint8)
        + hough_binaria.astype(np.uint8)
    )
    # Un pixel bien iluminado que no es claramente verde es piso con luz
    # (adoquin, banqueta, calle), no vegetacion ni techo: nunca se excluye.
    # Evita que la textura del adoquin y las lineas de Hough espurias lo tachen.
    verde_fuerte = (verde_lab > 0) & (verde_hsv > 0)
    iluminado_protegido = (l_suavizado >= cfg.exclusion_l_iluminada) & ~verde_fuerte
    exclusion = np.where(
        ((combinado >= cfg.exclusion_umbral) | (k_pistas >= cfg.exclusion_k_pistas))
        & ~iluminado_protegido,
        255,
        0,
    ).astype(np.uint8)
    vegetacion = np.where(vegetacion_score >= 0.55, 255, 0).astype(np.uint8)
    techo = np.where(techo_score >= 0.55, 255, 0).astype(np.uint8)
    pistas = np.where(combinado * 127.5 > 255, 255, combinado * 127.5).astype(np.uint8)
    detalle = {
        "vegetacion_color_pct": 100.0 * np.count_nonzero(
            ((verde_pista >= 0.55).astype(np.uint8))
        ) / float(gris.size),
        "vegetacion_textura_pct": 100.0 * np.count_nonzero(textura_alta) / float(gris.size),
        "techo_homogeneo_pct": 100.0 * np.count_nonzero(
            ((oscuro > 0) & (homogeneo > 0)).astype(np.uint8)
        ) / float(gris.size),
        "hough_pct": 100.0 * np.count_nonzero(rectilineos) / float(gris.size),
        "hough_lineas": int(0 if lineas is None else len(lineas)),
        "hough_imagen": rectilineos,
        "exclusion_pct": 100.0 * np.count_nonzero(exclusion) / float(gris.size),
    }
    return exclusion, vegetacion, techo, pistas, detalle


def calcular_mascara_transitable(
    bgr: np.ndarray,
    l_suavizado: np.ndarray,
    exclusion: np.ndarray,
    cfg: PipelineConfig,
    roi: Optional[np.ndarray] = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Estima calles/banquetas y permite restringir con ROI poligonal."""
    if bgr is None or bgr.size == 0:
        vacia = np.zeros((0, 0), dtype=np.uint8)
        return vacia, vacia

    alto, ancho = bgr.shape[:2]
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    saturacion = hsv[:, :, 1]
    baja_saturacion = (
        (saturacion <= cfg.transitable_saturacion_max)
        & (l_suavizado >= cfg.transitable_luminancia_min)
        & (l_suavizado <= cfg.transitable_luminancia_max)
    ).astype(np.uint8) * 255

    gris = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    bordes = cv2.Canny(gris, 50, 150)
    kernel_horizontal = cv2.getStructuringElement(cv2.MORPH_RECT, (31, 3))
    kernel_vertical = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 31))
    horizontal = cv2.morphologyEx(baja_saturacion, cv2.MORPH_CLOSE, kernel_horizontal)
    vertical = cv2.morphologyEx(baja_saturacion, cv2.MORPH_CLOSE, kernel_vertical)
    automatico = cv2.bitwise_or(horizontal, vertical)
    automatico = cv2.bitwise_and(automatico, cv2.bitwise_not(bordes))
    automatico = cv2.bitwise_and(automatico, cv2.bitwise_not(exclusion))

    roi_mask = np.zeros((alto, ancho), dtype=np.uint8)
    if roi is not None:
        poli = np.asarray(roi, dtype=np.int32)
        if poli.ndim == 2 and poli.shape[0] >= 3:
            if np.any(poli[:, 0] < 0) or np.any(poli[:, 0] >= ancho) or np.any(poli[:, 1] < 0) or np.any(poli[:, 1] >= alto):
                logger.warning("ROI fuera de los limites de la imagen")
            cv2.fillPoly(roi_mask, [poli], 255)
            transitable = cv2.bitwise_and(roi_mask, cv2.bitwise_not(exclusion))
        else:
            transitable = automatico
    else:
        transitable = automatico

    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    transitable = cv2.morphologyEx(transitable, cv2.MORPH_CLOSE, kernel)
    transitable = cv2.bitwise_and(transitable, cv2.bitwise_not(exclusion))
    return transitable, automatico


def calcular_sombra_oclusion(
    transitable: np.ndarray,
    exclusion: np.ndarray,
    niveles: np.ndarray,
    cfg: PipelineConfig,
) -> np.ndarray:
    """Marca la sombra que proyectan las copas de los arboles sobre lo transitable.

    Un tramo oscuro o tenue pegado a una copa grande se debe a que el follaje
    tapa la luz, no a una luminaria apagada, y no es el objetivo del pipeline.
    Solo cuentan las copas (componentes grandes de la exclusion tras una
    apertura, no el ruido disperso) y solo una franja corta junto a ellas, asi
    un tramo de calle oscuro lejos de los arboles sigue contando como falla.
    """
    vacia = np.zeros_like(transitable, dtype=np.uint8)
    if (
        transitable is None or transitable.size == 0
        or exclusion is None or exclusion.shape != transitable.shape
        or cfg.sombra_distancia_px_ref <= 0
    ):
        return vacia
    escala = np.sqrt(float(transitable.size) / float(cfg.h0 * cfg.w0))
    apertura = int(2 * round(cfg.sombra_apertura_px_ref * escala / 2.0) + 1)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (apertura, apertura))
    abierta = cv2.morphologyEx(np.where(exclusion > 0, 255, 0).astype(np.uint8), cv2.MORPH_OPEN, kernel)
    num, etiquetas, stats, _ = cv2.connectedComponentsWithStats(abierta, connectivity=8)
    area_min = cfg.sombra_copa_area_min_pct * transitable.size / 100.0
    grandes = [i for i in range(1, num) if stats[i, cv2.CC_STAT_AREA] >= area_min]
    if not grandes:
        return vacia
    copas = np.where(np.isin(etiquetas, grandes), 255, 0).astype(np.uint8)
    radio = max(1, int(round(cfg.sombra_distancia_px_ref * escala)))
    franja = cv2.dilate(copas, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * radio + 1, 2 * radio + 1)))
    sombra = (transitable > 0) & (franja > 0) & (niveles <= 1)
    return np.where(sombra, 255, 0).astype(np.uint8)
