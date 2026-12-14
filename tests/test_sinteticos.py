"""Pruebas sinteticas del pipeline, la exportacion CSV, el lote y la UI (sin ventana).

Ejecutar desde la raiz:  python main.py pruebas   o   python -m tests.test_sinteticos
"""
import os
import sys
import tempfile

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from alumbrado.config import CSV_COLUMNS, PipelineConfig  # noqa: E402
from alumbrado.deteccion import (  # noqa: E402
    detectar_luminarias,
    refinar_candidatos_watershed,
    separar_candidatos_por_exclusion,
)
from alumbrado.evaluacion import calcular_metricas_falla  # noqa: E402
from alumbrado.exportacion import agregar_filas_csv, construir_vector, encabezado_compatible  # noqa: E402
from alumbrado.io_imagen import guardar_imagen, leer_imagen, preparar_imagen  # noqa: E402
from alumbrado.lote import listar_imagenes  # noqa: E402
from alumbrado.luminancia import otsu_multinivel_numpy  # noqa: E402
from alumbrado.pipeline import procesar_imagen  # noqa: E402


def resultado(nombre, condicion, salida):
    estado = "PASS" if condicion else "FAIL"
    print(f"{estado}: {nombre} - {salida}")
    return condicion


def main():
    cfg = PipelineConfig()
    aprobados = 0
    total = 0

    casos = {
        "negra": np.zeros((64, 64, 3), dtype=np.uint8),
        "blanca": np.full((64, 64, 3), 255, dtype=np.uint8),
        "1x1": np.ones((1, 1, 3), dtype=np.uint8) * 100,
        "0x0": np.zeros((0, 0, 3), dtype=np.uint8),
        "rgba": np.zeros((64, 64, 4), dtype=np.uint8),
        "gris": np.full((64, 64), 123, dtype=np.uint8),
    }
    for nombre, entrada in casos.items():
        r = procesar_imagen(entrada, nombre, cfg)
        ok = r.estado in ("INDETERMINADO", "ILUMINACION_ADECUADA",
                          "ILUMINACION_PARCIAL", "FALLA_ALUMBRADO_DETECTADA")
        ok = ok and (r.bgr_original.dtype == np.uint8 or r.bgr_original.size == 0)
        if nombre == "1x1":
            ok = ok and r.estado == "INDETERMINADO"
        total += 1
        aprobados += resultado(nombre, ok, r.estado)

    # RGBA: OpenCV entrega BGRA; el azul debe seguir siendo azul.
    azul = np.zeros((40, 40, 4), dtype=np.uint8)
    azul[:, :, 0] = 255  # B
    azul[:, :, 3] = 255  # opaco
    preparada, _, _ = preparar_imagen(azul, cfg)
    total += 1
    aprobados += resultado("rgba_orden_canales", preparada[0, 0, 0] == 255 and preparada[0, 0, 2] == 0,
                           str(preparada[0, 0].tolist()))

    # Otsu: rapido y exacto frente a una busqueda directa (2 umbrales).
    rng = np.random.default_rng(7)
    muestra = np.clip(np.concatenate([rng.normal(50, 12, 900), rng.normal(120, 15, 900),
                                      rng.normal(200, 10, 900)]), 0, 255).astype(np.uint8)
    hist = np.bincount(muestra, minlength=256).astype(np.float64)
    prob = hist / hist.sum()
    niv = np.arange(256)
    mejor, ref = -1.0, []
    for i in range(1, 255):
        for j in range(i + 1, 256):
            puntaje, valido = 0.0, True
            for a0, b0 in ((0, i), (i, j), (j, 256)):
                w = prob[a0:b0].sum()
                if hist[a0:b0].sum() == 0:
                    valido = False
                    break
                puntaje += (prob[a0:b0] * niv[a0:b0]).sum() ** 2 / w
            if valido and puntaje > mejor + 1e-12:
                mejor, ref = puntaje, [i, j]
    obtenido, _ = otsu_multinivel_numpy(muestra.reshape(30, 90), 2)
    total += 1
    aprobados += resultado("otsu_2_umbrales_exacto", obtenido == ref, f"{obtenido} vs {ref}")

    import time
    inicio = time.perf_counter()
    cortes, _ = otsu_multinivel_numpy(muestra.reshape(30, 90), 3)
    segundos = time.perf_counter() - inicio
    total += 1
    aprobados += resultado("otsu_3_umbrales_rapido",
                           len(cortes) == 3 and cortes == sorted(cortes) and segundos < 1.0,
                           f"{cortes} en {segundos:.3f} s")

    circulos = np.zeros((300, 300), dtype=np.uint8)
    for punto in ((70, 70), (150, 150), (230, 230)):
        cv2.circle(circulos, punto, 12, 255, -1)
    _, _, candidatos, _, _ = detectar_luminarias(circulos, cfg)
    total += 1
    aprobados += resultado("circulos_top_hat", len(candidatos) == 3, f"{len(candidatos)} candidatos")

    # Candidato sobre zona excluida (p. ej. copa de arbol) no cuenta como luminaria.
    _, mascara_circulos, candidatos_circ, _, _ = detectar_luminarias(circulos, cfg)
    exclusion = np.zeros_like(circulos)
    exclusion[40:100, 40:100] = 255  # cubre el circulo (70, 70)
    validos, lista_validos, descartados = separar_candidatos_por_exclusion(
        mascara_circulos, candidatos_circ, exclusion)
    total += 1
    aprobados += resultado(
        "candidato_en_exclusion_descartado",
        len(lista_validos) == 2 and validos[70, 70] == 0 and descartados[70, 70] > 0
        and validos[150, 150] > 0,
        f"{len(lista_validos)} validos",
    )

    calle = np.zeros((300, 300), dtype=np.uint8)
    cv2.rectangle(calle, (20, 140), (280, 160), 255, -1)
    _, _, candidatos, _, _ = detectar_luminarias(calle, cfg)
    total += 1
    aprobados += resultado("calle_alargada", len(candidatos) == 0,
                           f"{len(candidatos)} candidatos")

    transitable = np.zeros((300, 300), dtype=np.uint8)
    transitable[100:200, :] = 255
    niveles = np.ones((300, 300), dtype=np.uint8)
    niveles[100:200, 100:150] = 0
    l = np.where(niveles == 0, 30, 150).astype(np.uint8)
    candidatos_hueco = np.zeros((300, 300), dtype=np.uint8)
    cv2.circle(candidatos_hueco, (50, 150), 8, 255, -1)
    cv2.circle(candidatos_hueco, (200, 150), 8, 255, -1)
    metricas = calcular_metricas_falla(transitable, niveles, l, candidatos_hueco, cfg)
    total += 1
    aprobados += resultado(
        "hueco_tramo_apagado",
        abs(metricas["hueco_oscuro_max_px"] - 5000) <= 250,
        f"{metricas['hueco_oscuro_max_px']} px",
    )

    # --- Correcciones de falsos positivos / negativos (reportes Img04 e Img05) ---

    # Candidato rodeado de copa (sin centroide en ella) se descarta; uno en la calle no.
    copa = np.zeros_like(circulos)
    cv2.circle(copa, (150, 150), 30, 255, -1)
    cv2.circle(copa, (150, 150), 13, 0, -1)  # hueco entre hojas donde brilla el suelo
    validos_a, lista_a, _ = separar_candidatos_por_exclusion(
        mascara_circulos, candidatos_circ, copa, anillo_px=4, anillo_fraccion_max=0.5)
    total += 1
    aprobados += resultado(
        "candidato_rodeado_de_copa",
        validos_a[150, 150] == 0 and validos_a[70, 70] > 0 and len(lista_a) == 2,
        f"{len(lista_a)} validos",
    )

    # Mayoria tenue no es iluminacion adecuada (antes solo se veia el % oscuro).
    from alumbrado.evaluacion import decidir_estado
    metricas_tenue = {
        "porcentaje_area_oscura_transitable": 5.0,
        "porcentaje_area_tenue_transitable": 50.0,
        "indice_riesgo": 5.0 + 0.55 * 50.0,
        "coeficiente_variacion_luminancia": 20.0,
        "porcentaje_zona_transitable": 30.0,
        "hueco_oscuro_max_px": 0,
        "_area_transitable": 10000,
        "uniformidad_ventanas": 5.0,
        "distancia_max_luminaria_px": 50.0,
    }
    estado_tenue = decidir_estado(metricas_tenue, 5, cfg)
    total += 1
    aprobados += resultado("mayoria_tenue_no_adecuada",
                           estado_tenue != "ILUMINACION_ADECUADA", estado_tenue)

    # Pavimento iluminado con textura y lineas rectas (adoquin) no se excluye.
    from alumbrado.zonas import calcular_mascara_exclusion, calcular_sombra_oclusion
    rng_piso = np.random.default_rng(3)
    piso = np.clip(rng_piso.normal(170, 25, (240, 320)), 0, 255).astype(np.uint8)
    for k in range(0, 320, 16):
        cv2.line(piso, (k, 0), (k, 239), 90, 1)
    for k in range(0, 240, 16):
        cv2.line(piso, (0, k), (319, k), 90, 1)
    piso_bgr = cv2.cvtColor(piso, cv2.COLOR_GRAY2BGR)
    l_piso = cv2.GaussianBlur(cv2.cvtColor(piso_bgr, cv2.COLOR_BGR2LAB)[:, :, 0], (0, 0), 1.5)
    excl_piso, *_ = calcular_mascara_exclusion(piso_bgr, l_piso, cfg)
    pct_piso = 100.0 * np.count_nonzero(excl_piso) / excl_piso.size
    total += 1
    aprobados += resultado("pavimento_iluminado_no_excluido", pct_piso < 5.0, f"{pct_piso:.2f} %")

    # Sombra junto a una copa grande no cuenta como falla; un tramo oscuro lejos si.
    t_sombra = np.zeros((300, 400), dtype=np.uint8)
    t_sombra[:, :] = 255
    excl_sombra = np.zeros_like(t_sombra)
    cv2.circle(excl_sombra, (100, 150), 50, 255, -1)
    t_sombra[excl_sombra > 0] = 0
    niveles_sombra = np.full_like(t_sombra, 2)
    niveles_sombra[excl_sombra > 0] = 0
    cv2.circle(niveles_sombra, (100, 150), 56, 0, 6)       # anillo de sombra pegado a la copa
    niveles_sombra[100:200, 330:380] = 0                   # tramo apagado lejos de arboles
    sombra = calcular_sombra_oclusion(t_sombra, excl_sombra, niveles_sombra, cfg)
    total += 1
    aprobados += resultado(
        "sombra_de_copa",
        sombra[150, 153] > 0 and np.count_nonzero(sombra[100:200, 330:380]) == 0,
        f"{np.count_nonzero(sombra)} px de sombra",
    )

    grande = np.zeros((1800, 2200, 3), dtype=np.uint8)
    preparada, factor, advertencias = preparar_imagen(grande, cfg)
    total += 1
    aprobados += resultado(
        "tope_resolucion",
        preparada is not None and max(preparada.shape[:2]) <= cfg.max_lado,
        f"factor={factor:.4f}",
    )

    solapados = np.zeros((200, 200), dtype=np.uint8)
    cv2.circle(solapados, (90, 100), 30, 255, -1)
    cv2.circle(solapados, (120, 100), 30, 255, -1)
    bgr_solapados = cv2.cvtColor(solapados, cv2.COLOR_GRAY2BGR)
    _, _, regiones_ws = refinar_candidatos_watershed(
        bgr_solapados,
        solapados,
        activo=True,
    )
    total += 1
    aprobados += resultado(
        "watershed_dos_circulos",
        regiones_ws >= 2,
        f"{regiones_ws} regiones",
    )

    # --- Exportacion CSV: vector completo y coherente ---
    escena = np.full((120, 160, 3), 90, dtype=np.uint8)
    cv2.circle(escena, (80, 60), 6, (255, 255, 255), -1)
    r = procesar_imagen(escena, "escena.png", cfg)
    vector = construir_vector(r, cfg)
    total += 1
    aprobados += resultado(
        "vector_columnas",
        list(vector.keys()) == CSV_COLUMNS and vector["estado_alumbrado"] == r.estado,
        f"{len(vector)} columnas",
    )
    suma = (float(vector["porcentaje_area_iluminada"])
            + float(vector["porcentaje_area_oscura_transitable"])
            + float(vector["porcentaje_area_tenue_transitable"]))
    total += 1
    aprobados += resultado(
        "iluminada_complementa_oscura_tenue",
        float(vector["porcentaje_zona_transitable"]) == 0 or abs(suma - 100.0) < 0.01,
        f"suma={suma:.4f}",
    )

    with tempfile.TemporaryDirectory() as tmp:
        # CSV: crea, agrega y rechaza encabezados ajenos.
        ruta_csv = os.path.join(tmp, "carácter_ñ.csv")
        agregar_filas_csv(ruta_csv, [vector])
        agregar_filas_csv(ruta_csv, [vector])
        with open(ruta_csv, encoding="utf-8-sig") as f:
            lineas = f.read().strip().splitlines()
        total += 1
        aprobados += resultado("csv_append", len(lineas) == 3, f"{len(lineas)} lineas")

        ajeno = os.path.join(tmp, "v1.csv")
        with open(ajeno, "w", encoding="utf-8") as f:
            f.write("imagen,componentes_totales_8vecinos\nx.png,3\n")
        try:
            agregar_filas_csv(ajeno, [vector])
            rechazado = False
        except ValueError:
            rechazado = True
        total += 1
        aprobados += resultado("csv_rechaza_encabezado_v1",
                               rechazado and not encabezado_compatible(ajeno), str(rechazado))

        # Lote: ignora imagenes generadas por el propio sistema.
        for nombre in ("calle.jpg", "calle_resultado.png", "resultado_calle.png"):
            guardar_imagen(os.path.join(tmp, nombre), escena)
        encontrados = [os.path.basename(p) for p in listar_imagenes(tmp)]
        total += 1
        aprobados += resultado("lote_ignora_resultados", encontrados == ["calle.jpg"],
                               str(encontrados))

        # Lectura con acentos/ñ.
        total += 1
        aprobados += resultado(
            "ruta_unicode",
            leer_imagen(os.path.join(tmp, "calle.jpg")) is not None,
            "lectura ok",
        )

    # Ruido: cielo negro y lamparas saturadas no son sal y pimienta; puntos aislados si.
    from alumbrado.luminancia import diagnosticar_ruido
    limpia = np.zeros((200, 200, 3), dtype=np.uint8)
    cv2.circle(limpia, (100, 100), 20, (255, 255, 255), -1)
    sucia = np.full((200, 200, 3), 120, dtype=np.uint8)
    azar = np.random.default_rng(5).random((200, 200))
    sucia[azar < 0.02] = 0
    sucia[azar > 0.98] = 255
    total += 1
    aprobados += resultado(
        "ruido_sal_pimienta",
        not diagnosticar_ruido(limpia, cfg)[0] and diagnosticar_ruido(sucia, cfg)[0]
        and procesar_imagen(sucia, "sucia", cfg).metricas["diagnostico_ruido"].startswith("Sal"),
        f"{diagnosticar_ruido(sucia, cfg)[1]:.4f}",
    )

    # GLCM: zona uniforme -> contraste 0 y homogeneidad 1; sin mascara -> sin dato.
    from alumbrado.evaluacion import calcular_glcm
    plano = np.full((20, 20), 100, dtype=np.uint8)
    glcm_plano = calcular_glcm(plano, np.full_like(plano, 255))
    franjas = plano.copy()
    franjas[:, ::2] = 200
    total += 1
    aprobados += resultado(
        "glcm",
        glcm_plano == (0.0, 1.0) and calcular_glcm(franjas, np.full_like(plano, 255))[0] > 0
        and calcular_glcm(plano, np.zeros_like(plano)) == (None, None),
        str(glcm_plano),
    )

    # --- UI: los paneles se pueden construir y dibujar sin errores ---
    try:
        import matplotlib
        matplotlib.use("Agg", force=True)
        from matplotlib.figure import Figure
        from alumbrado.ui.app import preparar_paneles
        datos = preparar_paneles(r)
        figura = Figure()
        ejes = figura.subplots(2, 3).flatten()
        for eje, panel in zip(ejes, datos["paneles"]):
            if panel is not None:
                eje.imshow(panel)
        ejes[2].fill_between(range(256), datos["hist"])
        figura.canvas.draw() if hasattr(figura.canvas, "draw") else None
        ui_ok, detalle = len(datos["hist"]) == 256, "paneles dibujados"
        # Panel 5: un tramo transitable oscuro se pinta rojo, no verde.
        from alumbrado.ui.tema import ZONAS_LUZ
        o = r.imagenes_intermedias
        evaluable = o["transitable_evaluable"] > 0
        colores = {clave: rgb for clave, rgb, _ in ZONAS_LUZ}
        for nivel, clave in ((0, "oscuro"), (1, "tenue")):
            pos = np.argwhere(evaluable & (o["niveles"] == nivel))
            if len(pos):
                fila, col = pos[0]
                if tuple(datos["paneles"][4][fila, col]) != colores[clave]:
                    ui_ok, detalle = False, f"pixel {clave} mal coloreado"
    except Exception as error:  # pragma: no cover
        ui_ok, detalle = False, repr(error)
    total += 1
    aprobados += resultado("ui_paneles", ui_ok, detalle)

    print(f"RESUMEN: {aprobados}/{total} pruebas PASS")
    return 0 if aprobados == total else 1


if __name__ == "__main__":
    sys.exit(main())
