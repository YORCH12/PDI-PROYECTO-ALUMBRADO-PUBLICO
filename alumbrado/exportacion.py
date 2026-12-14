"""Vector de caracteristicas y escritura del CSV.

Unica fuente de verdad para lo que se escribe en el CSV: la UI y el lote
llaman a construir_vector(), asi ambos producen exactamente las mismas columnas
con el mismo significado.
"""
import csv
import os
from typing import Optional

import numpy as np

from .config import CSV_COLUMNS, PipelineConfig
from .pipeline import ResultadoPipeline


def _promedio(candidatos: list, clave: str) -> float:
    valores = [float(c[clave]) for c in candidatos if clave in c]
    return round(float(np.mean(valores)), 4) if valores else 0.0


def construir_vector(
    resultado: ResultadoPipeline,
    cfg: PipelineConfig,
    area_max_px: Optional[int] = None,
) -> dict:
    """Arma la fila del CSV a partir de un ResultadoPipeline.

    Las columnas sin dato (p. ej. GLCM cuando no hay zona transitable) se dejan
    vacias en lugar de escribir 0.0, para no presentar un valor falso.
    """
    m = resultado.metricas
    candidatos = m.get("candidatos_validos", []) or []
    umbrales = m.get("umbrales_niveles", [0, 0, 0]) or [0, 0, 0]
    otsu_crudos = m.get("umbrales_otsu_crudos", []) or []
    pct_oscuro = float(m.get("porcentaje_area_oscura_transitable", 0.0))
    pct_tenue = float(m.get("porcentaje_area_tenue_transitable", 0.0))
    hay_transitable = float(m.get("porcentaje_zona_transitable", 0.0)) > 0

    if area_max_px is None:
        alto, ancho = resultado.bgr_original.shape[:2] if resultado.bgr_original.size else (0, 0)
        area_max_px = int(cfg.area_max_pct * max(1, alto * ancho) / 100.0)

    vector = {
        "imagen": resultado.nombre,
        "diagnostico_ruido": m.get("diagnostico_ruido", ""),
        "umbral_otsu": "/".join(str(int(u)) for u in otsu_crudos),
        "candidatos_luminaria": m.get("candidatos_validos_num", 0),
        # Los candidatos finales ya pasaron circularidad/excentricidad/contraste.
        "objetos_validos_forma": len(candidatos),
        "area_total_px": int(sum(int(c.get("area", 0)) for c in candidatos)),
        # % de la zona transitable con luz adecuada o sobreexpuesta (niveles 2 y 3).
        "porcentaje_area_iluminada": round(100.0 - pct_oscuro - pct_tenue, 4) if hay_transitable else 0.0,
        "perimetro_promedio": _promedio(candidatos, "perimetro"),
        "circularidad_promedio": _promedio(candidatos, "circularidad"),
        "excentricidad_promedio": _promedio(candidatos, "excentricidad"),
        "glcm_contraste": "" if m.get("glcm_contraste") is None else m["glcm_contraste"],
        "glcm_homogeneidad": "" if m.get("glcm_homogeneidad") is None else m["glcm_homogeneidad"],
        "estado_alumbrado": resultado.estado,
        "porcentaje_zona_transitable": m.get("porcentaje_zona_transitable", 0.0),
        "porcentaje_area_oscura_transitable": pct_oscuro,
        "porcentaje_area_tenue_transitable": pct_tenue,
        "huecos_oscuro_num": m.get("huecos_oscuro_num", 0),
        "hueco_oscuro_max_px": m.get("hueco_oscuro_max_px", 0),
        "espaciamiento_promedio_luminarias": m.get("espaciamiento_promedio_luminarias", 0.0),
        "coeficiente_variacion_luminancia": m.get("coeficiente_variacion_luminancia", 0.0),
        "porcentaje_zonas_excluidas": m.get("porcentaje_zonas_excluidas", 0.0),
        # % de lo transitable en sombra de copas; no entra en oscuro/tenue ni en la decision.
        "porcentaje_sombra_oclusion": m.get("porcentaje_sombra_oclusion", 0.0),
        "umbral_oscuro": umbrales[0],
        "umbral_tenue": umbrales[1],
        "nivel_riesgo": m.get("indice_riesgo", 0.0),
        "area_min": cfg.area_min_px_ref,
        "area_max": area_max_px,
        "apertura": cfg.apertura,
        "sigma": cfg.sigma_base,
        "factor_escala": resultado.factor_escala,
    }
    return {col: vector.get(col, "") for col in CSV_COLUMNS}


def encabezado_csv(ruta: str) -> Optional[list]:
    """Devuelve el encabezado de un CSV existente, o None si no existe/esta vacio."""
    if not os.path.exists(ruta) or os.path.getsize(ruta) == 0:
        return None
    with open(ruta, "r", newline="", encoding="utf-8-sig") as archivo:
        return next(csv.reader(archivo), None)


def encabezado_compatible(ruta: str) -> bool:
    encabezado = encabezado_csv(ruta)
    return encabezado is None or encabezado == CSV_COLUMNS


def agregar_filas_csv(ruta: str, filas: list) -> None:
    """Agrega filas al CSV (lo crea con encabezado si no existe).

    Lanza ValueError si el archivo existe con otras columnas, para no mezclar
    formatos (p. ej. un CSV de la v1).
    """
    if not encabezado_compatible(ruta):
        raise ValueError(
            f"El CSV '{ruta}' tiene un encabezado distinto al actual; usa otro archivo."
        )
    existe = encabezado_csv(ruta) is not None
    with open(ruta, "a" if existe else "w", newline="", encoding="utf-8-sig") as archivo:
        writer = csv.DictWriter(archivo, fieldnames=CSV_COLUMNS)
        if not existe:
            writer.writeheader()
        writer.writerows(filas)
