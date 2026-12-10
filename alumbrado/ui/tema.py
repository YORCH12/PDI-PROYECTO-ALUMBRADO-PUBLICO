"""Colores, textos fijos y etiquetas legibles de la interfaz."""

C = {
    "bg": "#07142B",        # fondo general
    "panel": "#0E2447",     # tarjetas / barra lateral
    "panel2": "#14325F",    # elementos elevados
    "borde": "#1F4A85",
    "acento": "#2F8CFF",
    "acento_h": "#5AA6FF",
    "claro": "#9CC9FF",
    "texto": "#E8F1FF",
    "tenue": "#7F9CC4",
    "ok": "#3DDC97",
    "parcial": "#FFC857",
    "falla": "#FF6B6B",
}

# Icono corto para la lista de imagenes.
ICONOS = {
    None: "·",
    "ILUMINACION_ADECUADA": "✔",
    "ILUMINACION_PARCIAL": "◐",
    "FALLA_ALUMBRADO_DETECTADA": "⚠",
    "INDETERMINADO": "?",
}

EQUIPO = ("Equipo 5 \n"
          " Integrado por: Jorge Samuel Mendoza Domínguez, Márquez Rosas José Humberto, "
          "Montes Martínez William Emir, Rábago Díaz Denzel Emmanuel")

# Texto y color del recuadro de diagnostico para cada estado del pipeline.
ESTADOS = {
    "ILUMINACION_ADECUADA": ("✔ ILUMINACIÓN ADECUADA", "ok"),
    "ILUMINACION_PARCIAL": ("◐ ILUMINACIÓN PARCIAL", "parcial"),
    "FALLA_ALUMBRADO_DETECTADA": ("⚠ FALLA DE ALUMBRADO DETECTADA", "falla"),
    "INDETERMINADO": ("? INDETERMINADO", "tenue"),
}

ETIQUETAS = {
    "imagen": "Imagen",
    "diagnostico_ruido": "Diagnóstico de ruido",
    "umbral_otsu": "Umbrales Otsu (crudos)",
    "candidatos_luminaria": "Luminarias candidatas (fuera de exclusión)",
    "objetos_validos_forma": "Objetos válidos por forma",
    "area_total_px": "Área total de candidatos (px)",
    "porcentaje_area_iluminada": "Transitable iluminada (%)",
    "perimetro_promedio": "Perímetro promedio",
    "circularidad_promedio": "Circularidad promedio",
    "excentricidad_promedio": "Excentricidad promedio",
    "glcm_contraste": "GLCM contraste",
    "glcm_homogeneidad": "GLCM homogeneidad",
    "estado_alumbrado": "Estado del alumbrado",
    "porcentaje_zona_transitable": "Zona transitable (% imagen)",
    "porcentaje_area_oscura_transitable": "Transitable oscura (%)",
    "porcentaje_area_tenue_transitable": "Transitable tenue (%)",
    "huecos_oscuro_num": "Huecos oscuros",
    "hueco_oscuro_max_px": "Hueco oscuro máximo (px)",
    "espaciamiento_promedio_luminarias": "Espaciamiento promedio (px)",
    "coeficiente_variacion_luminancia": "Coef. variación luminancia (%)",
    "porcentaje_zonas_excluidas": "Zonas excluidas (%)",
    "umbral_oscuro": "Umbral oscuro (L)",
    "umbral_tenue": "Umbral tenue (L)",
    "nivel_riesgo": "Índice de riesgo (0-100)",
    "area_min": "Área mínima (px ref.)",
    "area_max": "Área máxima (px)",
    "apertura": "Apertura (px)",
    "sigma": "Sigma",
    "factor_escala": "Factor de escala",
}
