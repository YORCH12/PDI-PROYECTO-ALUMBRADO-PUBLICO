"""Procesamiento por lote: todas las imagenes de una carpeta -> CSV + mapas de riesgo."""
import glob
import logging
import os

from .config import PipelineConfig
from .exportacion import agregar_filas_csv, construir_vector, encabezado_compatible
from .io_imagen import guardar_imagen
from .pipeline import leer_imagen, procesar_imagen


logger = logging.getLogger(__name__)

EXTENSIONES = ("*.jpg", "*.jpeg", "*.png", "*.bmp")
SUFIJO_RESULTADO = "_resultado"


def es_imagen_resultado(ruta: str) -> bool:
    """True para imagenes generadas por el propio sistema (no deben re-procesarse)."""
    base = os.path.splitext(os.path.basename(ruta))[0].lower()
    return base.endswith(SUFIJO_RESULTADO) or base.startswith("resultado_")


def listar_imagenes(carpeta: str) -> list:
    rutas = []
    for extension in EXTENSIONES:
        rutas.extend(glob.glob(os.path.join(carpeta, extension)))
    return sorted(set(r for r in rutas if not es_imagen_resultado(r)))


def ejecutar_lote(
    carpeta_imagenes: str,
    archivo_csv: str,
    carpeta_salida: str,
    cfg: PipelineConfig = None,
) -> list:
    cfg = cfg or PipelineConfig()
    if not encabezado_compatible(archivo_csv):
        raise ValueError(
            f"El CSV '{archivo_csv}' tiene otro encabezado; elige un archivo nuevo."
        )
    os.makedirs(carpeta_salida, exist_ok=True)
    rutas = listar_imagenes(carpeta_imagenes)
    if not rutas:
        logger.warning("No se encontraron imagenes en %s", carpeta_imagenes)

    filas = []
    for ruta in rutas:
        imagen = leer_imagen(ruta)
        if imagen is None:
            logger.warning("No se pudo leer %s", ruta)
            continue
        resultado = procesar_imagen(imagen, os.path.basename(ruta), cfg)
        filas.append(construir_vector(resultado, cfg))
        salida = resultado.imagenes_intermedias.get("mapa_riesgo", resultado.bgr_original)
        nombre_salida = os.path.splitext(resultado.nombre)[0] + SUFIJO_RESULTADO + ".png"
        guardar_imagen(os.path.join(carpeta_salida, nombre_salida), salida)
        logger.info("%s -> %s (%.1f s)", resultado.nombre, resultado.estado,
                    resultado.tiempos.get("total", 0.0))
        if resultado.advertencias:
            logger.warning("  avisos: %s", ", ".join(resultado.advertencias))

    if filas:
        agregar_filas_csv(archivo_csv, filas)
    return filas
