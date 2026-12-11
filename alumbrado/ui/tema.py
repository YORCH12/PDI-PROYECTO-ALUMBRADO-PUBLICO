"""Colores, fuentes, textos fijos y etiquetas legibles de la interfaz."""
import sys

# Tema oscuro: fondo negro, paneles gris casi negro, un solo acento azul apagado.
C = {
    "bg": "#000000",        # fondo general
    "panel": "#0D0D0F",     # barra lateral / cabecera
    "panel2": "#18181B",    # botones, listas, campos
    "borde": "#2A2A2E",     # separadores / hover de botones secundarios
    "acento": "#1D4ED8",    # boton primario / pestaña activa
    "acento_h": "#2563EB",  # hover del primario
    "claro": "#A1A1AA",     # titulos de graficas
    "texto": "#E4E4E7",     # texto principal
    "tenue": "#71717A",     # texto secundario
    "ok": "#22C55E",
    "parcial": "#EAB308",
    "falla": "#EF4444",
}

# Fuente disponible en cada sistema (Segoe UI no existe en macOS).
if sys.platform == "darwin":
    FUENTE = "Helvetica Neue"
elif sys.platform.startswith("win"):
    FUENTE = "Segoe UI"
else:
    FUENTE = "DejaVu Sans"

# Etiqueta corta del estado para la lista de imagenes.
ICONOS = {
    None: "pendiente",
    "ILUMINACION_ADECUADA": "adecuada",
    "ILUMINACION_PARCIAL": "parcial",
    "FALLA_ALUMBRADO_DETECTADA": "falla",
    "INDETERMINADO": "indeterminado",
}

EQUIPO = ("Equipo 5 \n"
          " Integrado por: Jorge Samuel Mendoza Domínguez, Márquez Rosas José Humberto, "
          "Montes Martínez William Emir, Rábago Díaz Denzel Emmanuel")

# Panel 5: lo transitable se pinta por nivel de luz, asi el verde significa
# "bien iluminado" y el rojo "oscuro". Lo excluido (arboles, techos) va en un
# gris azulado neutro: no se evalua, y antes el rojo se confundia con falta de luz.
# Colores RGB; preparar_paneles los convierte a BGR.
ZONAS_LUZ = (
    ("adecuado", (60, 200, 60), "Transitable iluminada"),
    ("tenue", (235, 200, 0), "Transitable tenue"),
    ("oscuro", (225, 50, 50), "Transitable oscura"),
    ("sombra", (170, 90, 220), "Sombra de árboles (no se evalúa)"),
    ("excluido", (80, 105, 140), "Excluido: árboles / techos"),
)

# Texto y color del recuadro de diagnostico para cada estado del pipeline.
ESTADOS = {
    "ILUMINACION_ADECUADA": ("ILUMINACIÓN ADECUADA", "ok"),
    "ILUMINACION_PARCIAL": ("ILUMINACIÓN PARCIAL", "parcial"),
    "FALLA_ALUMBRADO_DETECTADA": ("FALLA DE ALUMBRADO", "falla"),
    "INDETERMINADO": ("INDETERMINADO", "tenue"),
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
    "porcentaje_sombra_oclusion": "Sombra de árboles (% transitable)",
    "umbral_oscuro": "Umbral oscuro (L)",
    "umbral_tenue": "Umbral tenue (L)",
    "nivel_riesgo": "Índice de riesgo (0-100)",
    "area_min": "Área mínima (px ref.)",
    "area_max": "Área máxima (px)",
    "apertura": "Apertura (px)",
    "sigma": "Sigma",
    "factor_escala": "Factor de escala",
}
