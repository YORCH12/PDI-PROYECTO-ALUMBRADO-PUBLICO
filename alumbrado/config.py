"""Parametros del pipeline (PipelineConfig) y columnas del CSV compartidas por UI y lote."""
from dataclasses import dataclass


@dataclass(frozen=True)
class PipelineConfig:
    """Parametros compartidos por la UI, pipeline, lote y CSV."""

    # Resolucion de referencia del dataset; define la escala geometrica.
    w0: int = 640
    h0: int = 480

    # Limite de resolucion para controlar memoria y tiempo.
    max_lado: int = 1600
    # Imagen menor que este lado se procesa sin ampliarla y se marca como reducida.
    min_lado: int = 32

    # Suavizado.
    sigma_base: float = 1.5

    # Cuantizacion de luminancia absoluta.
    l_oscuro_abs: int = 45
    l_tenue_abs: int = 90
    otsu_niveles: int = 3

    # Segmentacion de candidatos.
    apertura: int = 5
    apertura_min: int = 3
    apertura_max: int = 21
    top_hat_kernel_base: int = 25
    area_min_px_ref: int = 20
    area_max_pct: float = 5.0
    circularidad_min: float = 0.20
    excentricidad_max: float = 0.95
    contraste_local_min: float = 5.0
    prominencia_minima: float = 8.0

    # Exclusion natural.
    exclusion_umbral: float = 1.35
    exclusion_k_pistas: int = 3
    vegetacion_peso: float = 1.0
    techo_peso: float = 1.0
    textura_peso: float = 0.25
    vegetacion_color_peso: float = 0.75
    verde_lab_a_max: float = 118.0
    verde_saturacion_min: float = 55
    verde_hue_max: float = 95
    verde_variacion_min: float = 8.0
    techo_oscuridad_max: float = 70.0
    techo_varianza_max: float = 12.0
    hueco_area_min_px_ref: int = 40
    hueco_cierre_base: int = 5
    uniforme_ventana_px_ref: int = 32
    uniforme_ventana_oscuro_pct: float = 25.0
    distancia_max_luminaria_px: float = 160.0
    watershed_activo: bool = True
    transitable_saturacion_max: float = 55.0
    transitable_luminancia_min: float = 35.0
    transitable_luminancia_max: float = 220.0

    # Decision por cobertura transitables.
    cobertura_oscura_adecuada_pct: float = 10.0
    cobertura_oscura_parcial_pct: float = 25.0
    cv_parcial: float = 35.0
    hueco_max_pct: float = 5.0


CSV_COLUMNS = [
    "imagen",
    "diagnostico_ruido",
    "umbral_otsu",
    "candidatos_luminaria",
    "objetos_validos_forma",
    "area_total_px",
    "porcentaje_area_iluminada",
    "perimetro_promedio",
    "circularidad_promedio",
    "excentricidad_promedio",
    "glcm_contraste",
    "glcm_homogeneidad",
    "estado_alumbrado",
    "porcentaje_zona_transitable",
    "porcentaje_area_oscura_transitable",
    "porcentaje_area_tenue_transitable",
    "huecos_oscuro_num",
    "hueco_oscuro_max_px",
    "espaciamiento_promedio_luminarias",
    "coeficiente_variacion_luminancia",
    "porcentaje_zonas_excluidas",
    "umbral_oscuro",
    "umbral_tenue",
    "nivel_riesgo",
    "area_min",
    "area_max",
    "apertura",
    "sigma",
    "factor_escala",
]
