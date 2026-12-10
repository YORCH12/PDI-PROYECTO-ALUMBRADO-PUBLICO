"""Diagnostico de alumbrado publico nocturno (v2) - Equipo 5.

Modulos:
    config      Parametros (PipelineConfig) y columnas del CSV.
    io_imagen   Lectura, guardado y preparacion de imagenes.
    luminancia  Canal L CIELAB, Otsu multinivel y 4 niveles de luz.
    deteccion   Detectores de luminarias, filtros de forma y watershed.
    zonas       Mascaras de exclusion (vegetacion/techos) y zona transitable.
    evaluacion  Metricas de falla, decision de estado y mapa de riesgo.
    pipeline    Orquestador procesar_imagen() -> ResultadoPipeline.
    exportacion Vector de caracteristicas y escritura del CSV.
    lote        Procesamiento por carpeta.
    ui          Interfaz grafica Tkinter.
"""
from .config import CSV_COLUMNS, PipelineConfig
from .pipeline import ResultadoPipeline, leer_imagen, procesar_imagen

__all__ = ["CSV_COLUMNS", "PipelineConfig", "ResultadoPipeline", "leer_imagen", "procesar_imagen"]
