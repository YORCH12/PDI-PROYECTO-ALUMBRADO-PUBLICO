"""
Diagnostico experimental del pipeline actual.
No modifica ni importa la interfaz; reproduce las etapas sobre las imagenes indicadas.
"""
import csv
import glob
import os

import cv2
import numpy as np


NOMBRES = ("Eq5_Img02.jpg", "Eq5_Img01.jpg", "Eq5_Img03.jpg", "cuadradono.jpeg")
AREA_MINIMA = 100
_AQUI = os.path.dirname(os.path.abspath(__file__))
CARPETA_SALIDA = os.path.join(_AQUI, "diagnostico")
CARPETA_IMAGENES = os.path.abspath(os.path.join(_AQUI, "..", "..", "imagenes"))


def leer_imagen(ruta):
    datos = np.fromfile(ruta, dtype=np.uint8)
    return cv2.imdecode(datos, cv2.IMREAD_COLOR)


def guardar_imagen(ruta, imagen):
    extension = os.path.splitext(ruta)[1] or ".png"
    ok, buf = cv2.imencode(extension, imagen)
    if ok:
        buf.tofile(ruta)
    return ok


def histograma(gris):
    if gris is None or gris.size == 0:
        return np.zeros(256, dtype=np.float64)
    hist = cv2.calcHist([gris], [0], None, [256], [0, 256]).flatten().astype(np.float64)
    return hist


def entropia_histograma(hist):
    total = float(np.sum(hist))
    if total <= 0:
        return 0.0
    probabilidades = hist[hist > 0] / total
    return float(-np.sum(probabilidades * np.log2(probabilidades)))


def percentiles(arreglo):
    plano = np.asarray(arreglo).ravel()
    if plano.size == 0:
        return {f"p{p}": 0.0 for p in (1, 5, 25, 50, 75, 95, 99)}
    return {f"p{p}": float(np.percentile(plano, p)) for p in (1, 5, 25, 50, 75, 95, 99)}


def agregar_titulo(imagen, titulo, ancho):
    lienzo = np.full((45, ancho, 3), (18, 18, 18), dtype=np.uint8)
    cv2.putText(
        lienzo,
        titulo,
        (12, 29),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.65,
        (220, 220, 220),
        1,
        cv2.LINE_AA,
    )
    return cv2.vconcat([lienzo, imagen])


def ajustar_visual(imagen, ancho_maximo, alto_maximo):
    alto, ancho = imagen.shape[:2]
    escala = min(ancho_maximo / float(ancho), alto_maximo / float(alto), 1.0)
    if escala < 1.0:
        nuevo_ancho = max(1, int(round(ancho * escala)))
        nuevo_alto = max(1, int(round(alto * escala)))
        return cv2.resize(imagen, (nuevo_ancho, nuevo_alto), interpolation=cv2.INTER_AREA)
    return imagen


def a_uint8(imagen):
    return np.clip(imagen, 0, 255).astype(np.uint8)


def a_rgb_miniatura(imagen):
    if imagen.ndim == 2:
        return cv2.cvtColor(imagen, cv2.COLOR_GRAY2BGR)
    return imagen


def guardar_mosaico(rutas_tituladas, ruta_salida, tamano_celda=(520, 340)):
    ancho_celda, alto_celda = tamano_celda
    paneles = []
    for titulo, ruta in rutas_tituladas:
        imagen = leer_imagen(ruta)
        if imagen is None:
            continue
        alto, ancho = imagen.shape[:2]
        escala = min(ancho_celda / float(ancho), alto_celda / float(alto))
        nuevo_ancho = max(1, int(round(ancho * escala)))
        nuevo_alto = max(1, int(round(alto * escala)))
        imagen = cv2.resize(imagen, (nuevo_ancho, nuevo_alto), interpolation=cv2.INTER_AREA)
        lienzo = np.full((alto_celda, ancho_celda, 3), (40, 40, 40), dtype=np.uint8)
        x = (ancho_celda - nuevo_ancho) // 2
        y = (alto_celda - nuevo_alto) // 2
        lienzo[y:y + nuevo_alto, x:x + nuevo_ancho] = imagen
        lienzo = agregar_titulo(lienzo, titulo, ancho_celda)
        paneles.append(lienzo)

    if not paneles:
        return

    alto_panel = paneles[0].shape[0]
    ancho_panel = paneles[0].shape[1]
    filas = []
    for inicio in range(0, len(paneles), 3):
        fila = paneles[inicio:inicio + 3]
        while len(fila) < 3:
            fila.append(np.full((alto_panel, ancho_panel, 3), (40, 40, 40), dtype=np.uint8))
        filas.append(cv2.hconcat(fila))
    cv2.imwrite(ruta_salida, cv2.vconcat(filas))


def calcular_luminancia_normalizada(bgr):
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    l_original = cv2.split(lab)[0]
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (35, 35))
    fondo = cv2.morphologyEx(l_original, cv2.MORPH_CLOSE, kernel)

    divisor_seguro = fondo.copy()
    divisor_seguro[divisor_seguro == 0] = 1
    l_prima = cv2.divide(l_original, divisor_seguro, scale=255)
    l_prima = a_uint8(l_prima)
    return l_original, fondo, l_prima


def diagnosticar_imagen(ruta):
    bgr = leer_imagen(ruta)
    if bgr is None:
        raise ValueError("No se pudo leer la imagen")
    if bgr.size == 0 or bgr.shape[0] == 0 or bgr.shape[1] == 0:
        raise ValueError("Imagen de dimensiones invalidas")

    alto, ancho = bgr.shape[:2]
    area_total = alto * ancho
    l_original, fondo, l_prima = calcular_luminancia_normalizada(bgr)

    hist_l = histograma(l_original)
    hist_lp = histograma(l_prima)

    propor_extremos_l = (
        hist_l[0] + hist_l[1] + hist_l[254] + hist_l[255]
    ) / area_total

    hist_lp_0 = float(hist_lp[0])
    hist_lp_1_254_255 = float(hist_lp[1] + hist_lp[254] + hist_lp[255])
    proporcion_extremos_lp = (hist_lp_0 + hist_lp[1] + hist_lp[254] + hist_lp[255]) / area_total

    if proporcion_extremos_lp > 0.015:
        filtrada = cv2.medianBlur(l_prima, 5)
        filtro = "mediana"
    else:
        filtrada = cv2.GaussianBlur(l_prima, (5, 5), 0)
        filtro = "gaussiano"

    umbral, otsu_binario = cv2.threshold(
        filtrada,
        0,
        255,
        cv2.THRESH_BINARY + cv2.THRESH_OTSU,
    )
    otsu_invertida = cv2.bitwise_not(otsu_binario)

    num_labels, labels, stats, centroides = cv2.connectedComponentsWithStats(
        otsu_binario,
        connectivity=8,
    )

    mascara_valida = np.zeros_like(otsu_binario, dtype=np.uint8)
    componentes = []
    for indice in range(1, num_labels):
        area = int(stats[indice, cv2.CC_STAT_AREA])
        if area >= AREA_MINIMA:
            mascara_valida[labels == indice] = 255
            componentes.append({
                "etiqueta": indice,
                "area": area,
                "bbox": (
                    int(stats[indice, cv2.CC_STAT_LEFT]),
                    int(stats[indice, cv2.CC_STAT_TOP]),
                    int(stats[indice, cv2.CC_STAT_WIDTH]),
                    int(stats[indice, cv2.CC_STAT_HEIGHT]),
                ),
            })

    resultado_watershed = bgr.copy()
    if np.count_nonzero(mascara_valida) > 0:
        kernel = np.ones((3, 3), np.uint8)
        fondo_seguro = cv2.dilate(mascara_valida, kernel, iterations=2)
        distancia = cv2.distanceTransform(mascara_valida, cv2.DIST_L2, 5)
        distancia_maxima = float(distancia.max())
        if distancia_maxima > 0:
            _, primer_plano = cv2.threshold(
                distancia,
                0.45 * distancia_maxima,
                255,
                cv2.THRESH_BINARY,
            )
        else:
            primer_plano = np.zeros_like(mascara_valida, dtype=np.uint8)

        primer_plano = np.uint8(primer_plano)
        desconocido = cv2.subtract(fondo_seguro, primer_plano)
        _, marcadores = cv2.connectedComponents(primer_plano)
        marcadores = marcadores.astype(np.int32) + 1
        marcadores[desconocido == 255] = 0
        marcadores = cv2.watershed(resultado_watershed, marcadores)
        resultado_watershed[marcadores == -1] = [0, 0, 255]

    for componente in componentes:
        x, y, ancho_bbox, alto_bbox = componente["bbox"]
        cv2.rectangle(
            resultado_watershed,
            (x, y),
            (x + ancho_bbox, y + alto_bbox),
            (0, 255, 255),
            2,
        )

    pixeles_blancos_otsu = int(np.count_nonzero(otsu_binario == 255))
    pixeles_negros_otsu = int(np.count_nonzero(otsu_binario == 0))
    mascara_blanca = otsu_binario == 255
    mascara_negra = otsu_binario == 0
    l_en_255 = float(np.mean(l_original[mascara_blanca])) if np.any(mascara_blanca) else 0.0
    l_en_0 = float(np.mean(l_original[mascara_negra])) if np.any(mascara_negra) else 0.0

    fondo_p = percentiles(fondo)
    l_p = percentiles(l_original)
    lp_p = percentiles(l_prima)

    areas = [componente["area"] for componente in componentes]
    areas_ordenadas = sorted(areas, reverse=True)
    gigantes = [area for area in areas_ordenadas if area / area_total > 0.05]
    area_valida = int(np.sum(mascara_valida > 0))
    porcentaje_gigantes_sobre_area_valida = (
        100.0 * sum(gigantes) / area_valida if area_valida > 0 else 0.0
    )
    componentes_solo_area = sum(
        1 for componente in componentes
        if componente["area"] >= AREA_MINIMA
    )

    stem = os.path.splitext(os.path.basename(ruta))[0]
    carpeta = os.path.join(CARPETA_SALIDA, stem)
    os.makedirs(carpeta, exist_ok=True)

    l_original_bgr = cv2.cvtColor(l_original, cv2.COLOR_GRAY2BGR)
    fondo_bgr = cv2.cvtColor(fondo, cv2.COLOR_GRAY2BGR)
    lp_bgr = cv2.cvtColor(l_prima, cv2.COLOR_GRAY2BGR)
    filtrada_bgr = cv2.cvtColor(filtrada, cv2.COLOR_GRAY2BGR)
    otsu_bgr = cv2.cvtColor(otsu_binario, cv2.COLOR_GRAY2BGR)
    componentes_bgr = cv2.cvtColor(mascara_valida, cv2.COLOR_GRAY2BGR)

    mapa_calor_fondo = cv2.applyColorMap(fondo, cv2.COLORMAP_JET)
    mapa_calor_l = cv2.applyColorMap(l_original, cv2.COLORMAP_JET)
    mapa_calor_lp = cv2.applyColorMap(l_prima, cv2.COLORMAP_JET)

    rutas_tituladas = [
        ("1_original", guardar_archivo(carpeta, "1_original.png", bgr)),
        ("2_canal_L_original", guardar_archivo(carpeta, "2_canal_L_original.png", l_original_bgr)),
        ("3_fondo_estimado", guardar_archivo(carpeta, "3_fondo_estimado.png", fondo_bgr)),
        ("4_fondo_mapa_calor", guardar_archivo(carpeta, "4_fondo_mapa_calor.png", mapa_calor_fondo)),
        ("5_L_prima_normalizado", guardar_archivo(carpeta, "5_L_prima_normalizado.png", lp_bgr)),
        ("6_L_prima_mapa_calor", guardar_archivo(carpeta, "6_L_prima_mapa_calor.png", mapa_calor_lp)),
        ("7_filtrada", guardar_archivo(carpeta, "7_filtrada.png", filtrada_bgr)),
        ("8_Otsu", guardar_archivo(carpeta, "8_Otsu.png", otsu_bgr)),
        ("9_componentes", guardar_archivo(carpeta, "9_componentes.png", componentes_bgr)),
        ("10_watershed", guardar_archivo(carpeta, "10_watershed.png", resultado_watershed)),
    ]

    guardar_mosaico(rutas_tituladas, os.path.join(carpeta, "mosaico.png"))

    return {
        "imagen": os.path.basename(ruta),
        "ancho": ancho,
        "alto": alto,
        "area_imagen": area_total,
        "fondo_p1": fondo_p["p1"],
        "fondo_p5": fondo_p["p5"],
        "fondo_p25": fondo_p["p25"],
        "fondo_p50": fondo_p["p50"],
        "fondo_p75": fondo_p["p75"],
        "fondo_p95": fondo_p["p95"],
        "fondo_p99": fondo_p["p99"],
        "fondo_min": float(fondo.min()),
        "fondo_std": float(fondo.std()),
        "l_p1": l_p["p1"],
        "l_p50": l_p["p50"],
        "l_p99": l_p["p99"],
        "l_std": float(l_original.std()),
        "l_entropia": entropia_histograma(hist_l),
        "l_extremos_pct": 100.0 * propor_extremos_l,
        "lp_p1": lp_p["p1"],
        "lp_p50": lp_p["p50"],
        "lp_p99": lp_p["p99"],
        "lp_std": float(l_prima.std()),
        "lp_entropia": entropia_histograma(hist_lp),
        "lp_bin0_pct": 100.0 * hist_lp[0] / area_total,
        "lp_extremos_pct": 100.0 * proporcion_extremos_lp,
        "lp_ruido_unico": filtro,
        "l_255_mean": l_en_255,
        "l_0_mean": l_en_0,
        "otsu_umbral": float(umbral),
        "otsu_255_px": pixeles_blancos_otsu,
        "otsu_255_pct": 100.0 * pixeles_blancos_otsu / area_total,
        "otsu_0_pct": 100.0 * pixeles_negros_otsu / area_total,
        "componentes_brutos": num_labels - 1,
        "componentes_area100": len(componentes),
        "componentes_solo_area": componentes_solo_area,
        "gigantes_gt5pct": len(gigantes),
        "areas_gigantes_px": sum(gigantes),
        "gigantes_sobre_valida_pct": porcentaje_gigantes_sobre_area_valida,
        "area_valida_px": area_valida,
        "area_valida_pct": 100.0 * area_valida / area_total,
        "area_maxima": max(areas_ordenadas) if areas_ordenadas else 0,
        "area_minima": min(areas_ordenadas) if areas_ordenadas else 0,
        "carpeta": carpeta,
        "mosaico": os.path.join(carpeta, "mosaico.png"),
    }


def guardar_archivo(carpeta, nombre, imagen):
    ruta = os.path.join(carpeta, nombre)
    guardar_imagen(ruta, imagen)
    return ruta


def main():
    os.makedirs(CARPETA_SALIDA, exist_ok=True)
    filas = []
    for nombre in NOMBRES:
        ruta = os.path.join(CARPETA_IMAGENES, nombre)
        if not os.path.exists(ruta):
            coincidencias = glob.glob(os.path.join(CARPETA_IMAGENES, "**", nombre), recursive=True)
            if coincidencias:
                ruta = coincidencias[0]
        if not os.path.exists(ruta):
            print("No encontrada:", nombre)
            continue
        filas.append(diagnosticar_imagen(ruta))

    ruta_csv = os.path.join(CARPETA_SALIDA, "resumen.csv")
    if filas:
        with open(ruta_csv, "w", newline="", encoding="utf-8") as archivo:
            escritor = csv.DictWriter(archivo, fieldnames=list(filas[0].keys()))
            escritor.writeheader()
            escritor.writerows(filas)

    for fila in filas:
        print(
            "{imagen}: {ancho}x{alto}; fondo[p1,p50,p99]={fondo_p1:.2f},{fondo_p50:.2f},{fondo_p99:.2f}; "
            "L[p1,p50,p99]={l_p1:.2f},{l_p50:.2f},{l_p99:.2f}; "
            "L'[p1,p50,p99]={lp_p1:.2f},{lp_p50:.2f},{lp_p99:.2f}; "
            "Otsu={otsu_umbral:.2f}, 255={otsu_255_pct:.2f}%, L255={l_255_mean:.2f}, L0={l_0_mean:.2f}; "
            "componentes={componentes_area100}, gigantes>5%={gigantes_gt5pct}, "
            "gigantes_sobre_valida={gigantes_sobre_valida_pct:.2f}%, "
            "area_valida={area_valida_pct:.2f}%; mosaico={mosaico}".format(**fila)
        )
    print("Resumen:", ruta_csv)


if __name__ == "__main__":
    main()
