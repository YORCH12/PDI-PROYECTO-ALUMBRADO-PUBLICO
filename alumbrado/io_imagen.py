"""Entrada/salida de imagenes y preparacion (validacion, conversion, escala)."""
import logging
import os
from typing import Optional

import cv2
import numpy as np

from .config import PipelineConfig


logger = logging.getLogger(__name__)


def leer_imagen(ruta: str) -> Optional[np.ndarray]:
    """Carga una imagen sin depender de la codificacion local de rutas."""
    try:
        if not ruta or not os.path.exists(ruta):
            return None
        datos = np.fromfile(ruta, dtype=np.uint8)
        if datos.size == 0:
            return None
        return cv2.imdecode(datos, cv2.IMREAD_UNCHANGED)
    except Exception as error:
        logger.error("No se pudo leer %s: %s", ruta, error)
        return None


def preparar_imagen(
    entrada: np.ndarray,
    cfg: PipelineConfig,
) -> tuple[Optional[np.ndarray], float, list]:
    """
    Valida, convierte y redimensiona una imagen.
    Alpha se compone sobre negro; escala de grises se convierte a BGR.
    """
    advertencias = []
    if entrada is None:
        advertencias.append("entrada_nula")
        return None, 1.0, advertencias
    if not isinstance(entrada, np.ndarray):
        advertencias.append("tipo_no_ndarray")
        return None, 1.0, advertencias
    if entrada.size == 0 or entrada.ndim < 2 or entrada.shape[0] == 0 or entrada.shape[1] == 0:
        advertencias.append("imagen_vacia")
        return None, 1.0, advertencias

    try:
        if entrada.dtype != np.uint8:
            entrada = np.clip(entrada, 0, 255).astype(np.uint8)
            advertencias.append("dtype_convertido_a_uint8")

        if entrada.ndim == 2:
            bgr = cv2.cvtColor(entrada, cv2.COLOR_GRAY2BGR)
        elif entrada.shape[2] == 1:
            bgr = cv2.cvtColor(entrada[:, :, 0], cv2.COLOR_GRAY2BGR)
        elif entrada.shape[2] == 4:
            # OpenCV entrega BGRA: los 3 primeros canales ya son BGR.
            color = entrada[:, :, :3]
            alpha = entrada[:, :, 3:4].astype(np.float32) / 255.0
            bgr = np.floor(color.astype(np.float32) * alpha).astype(np.uint8)
            advertencias.append("canal_alfa_compuesto_sobre_negro")
        elif entrada.shape[2] >= 3:
            bgr = entrada[:, :, :3].copy()
        else:
            advertencias.append("sin_canales_rgb")
            return None, 1.0, advertencias
    except Exception as error:
        advertencias.append("conversion_imagen_fallida")
        logger.error("Fallo al convertir imagen: %s", error)
        return None, 1.0, advertencias

    alto, ancho = bgr.shape[:2]
    lado_mayor = max(alto, ancho)
    if lado_mayor > cfg.max_lado:
        factor = cfg.max_lado / float(lado_mayor)
        nuevo_ancho = max(1, int(round(ancho * factor)))
        nuevo_alto = max(1, int(round(alto * factor)))
        bgr = cv2.resize(bgr, (nuevo_ancho, nuevo_alto), interpolation=cv2.INTER_AREA)
        advertencias.append("imagen_redimensionada")
        factor_escala = factor
    else:
        factor_escala = 1.0

    alto, ancho = bgr.shape[:2]
    if min(alto, ancho) < cfg.min_lado:
        advertencias.append("imagen_menor_que_min_lado")

    return bgr, float(factor_escala), advertencias


def guardar_imagen(ruta: str, imagen: np.ndarray) -> bool:
    """Guarda una imagen soportando rutas con acentos/ñ (imencode + tofile)."""
    if imagen is None or imagen.size == 0:
        return False
    extension = os.path.splitext(ruta)[1] or ".png"
    ok, buffer = cv2.imencode(extension, imagen)
    if ok:
        buffer.tofile(ruta)
    return bool(ok)
