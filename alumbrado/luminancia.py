"""Luminancia absoluta (canal L CIELAB), Otsu multinivel y cuantizacion en 4 niveles."""
import cv2
import numpy as np

from .config import PipelineConfig


def diagnosticar_ruido(bgr: np.ndarray, cfg: PipelineConfig) -> tuple[bool, float]:
    """Detecta ruido sal y pimienta. Devuelve (hay_ruido, fraccion_de_impulsos)."""
    if bgr is None or bgr.size == 0:
        return False, 0.0
    gris = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    extremos = (gris <= 1) | (gris >= 254)
    aislados = cv2.absdiff(gris, cv2.medianBlur(gris, 3)) > cfg.ruido_impulsivo_salto
    fraccion = float(np.count_nonzero(extremos & aislados)) / float(gris.size)
    return fraccion > cfg.ruido_impulsivo_fraccion_max, fraccion


def calcular_luminancia_absoluta(
    bgr: np.ndarray,
    cfg: PipelineConfig,
    mediana: bool = False,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    """Calcula canal L CIELAB original y suavizado, sin normalizar por fondo.

    Con `mediana` (ruido sal y pimienta) se aplica mediana 5x5 antes del Gaussiano.
    """
    if bgr is None or bgr.size == 0 or bgr.ndim != 3:
        vacia = np.zeros((0, 0), dtype=np.uint8)
        return vacia, vacia, vacia, 0.0

    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    l_original = cv2.split(lab)[0].astype(np.uint8)

    alto, ancho = bgr.shape[:2]
    escala_area = np.sqrt(float(alto * ancho) / float(cfg.h0 * cfg.w0))
    escala_area = max(escala_area, 0.25)
    sigma = cfg.sigma_base * escala_area
    base = cv2.medianBlur(l_original, 5) if mediana else l_original
    l_suavizado = cv2.GaussianBlur(base, (0, 0), sigmaX=sigma, sigmaY=sigma)
    l_suavizado = np.clip(l_suavizado, 0, 255).astype(np.uint8)

    mapa_calor = cv2.applyColorMap(l_suavizado, cv2.COLORMAP_INFERNO)
    return l_original, l_suavizado, mapa_calor, float(sigma)


def otsu_multinivel_numpy(gris: np.ndarray, numero_umbral: int = 3) -> tuple[list[int], np.ndarray]:
    """Otsu multinivel (2 o 3 umbrales) por busqueda exhaustiva vectorizada.

    Maximiza la varianza entre clases sum(w_c * mu_c^2) = sum(S_c^2 / w_c), con
    w_c y S_c obtenidos de sumas acumuladas del histograma: cada clase [a, b)
    cuesta O(1). Se recorre el primer corte en Python y los demas con NumPy,
    asi la busqueda completa (2.7 millones de tripletas) tarda < 1 s.
    Una combinacion es invalida si alguna clase queda sin pixeles; ante empate
    gana la primera en orden lexicografico (i, j, k).
    """
    if gris is None or gris.size == 0:
        return [], np.zeros(256, dtype=np.float64)

    hist, _ = np.histogram(gris.ravel(), bins=256, range=(0, 256))
    hist = hist.astype(np.float64)
    total = float(hist.sum())
    if total <= 0 or numero_umbral not in (2, 3):
        return [], hist

    prob = hist / total
    niveles = np.arange(256, dtype=np.float64)
    # Acumulados con P[0] = 0: la clase [a, b) tiene peso P[b] - P[a].
    p_acum = np.concatenate(([0.0], np.cumsum(prob)))
    s_acum = np.concatenate(([0.0], np.cumsum(prob * niveles)))
    n_acum = np.concatenate(([0], np.cumsum(hist.astype(np.int64))))

    def termino(a, b):
        """S^2 / w de la clase [a, b) y mascara de clase no vacia (arreglos)."""
        peso = p_acum[b] - p_acum[a]
        suma = s_acum[b] - s_acum[a]
        valida = (n_acum[b] - n_acum[a]) > 0
        with np.errstate(divide="ignore", invalid="ignore"):
            valor = np.where(valida, suma * suma / np.where(valida, peso, 1.0), 0.0)
        return valor, valida

    mejor_puntaje = -1.0
    mejores = []
    if numero_umbral == 2:
        i = np.arange(1, 255)[:, None]
        j = np.arange(2, 256)[None, :]
        t0, v0 = termino(0, i)
        t1, v1 = termino(i, j)
        t2, v2 = termino(j, 256)
        puntaje = np.where(v0 & v1 & v2 & (j > i), t0 + t1 + t2, -np.inf)
        idx = int(np.argmax(puntaje))
        if np.isfinite(puntaje.flat[idx]):
            fila, col = divmod(idx, puntaje.shape[1])
            mejores = [int(i[fila, 0]), int(j[0, col])]
        return mejores, hist

    j = np.arange(2, 255)[:, None]
    k = np.arange(3, 256)[None, :]
    t2, v2 = termino(j, k)
    t3, v3 = termino(k, 256)
    resto = np.where(v2 & v3 & (k > j), t2 + t3, -np.inf)
    for i in range(1, 254):
        t0, v0 = termino(0, i)
        if not v0:
            continue
        t1, v1 = termino(i, j)  # columna (j)
        puntaje = np.where(v1 & (j > i), t0 + t1, -np.inf) + resto
        idx = int(np.argmax(puntaje))
        valor = float(puntaje.flat[idx])
        if np.isfinite(valor) and valor > mejor_puntaje:
            mejor_puntaje = valor
            fila, col = divmod(idx, puntaje.shape[1])
            mejores = [i, int(j[fila, 0]), int(k[0, col])]

    return mejores, hist


def cuantizar_luminancia(
    l_suavizado: np.ndarray,
    cfg: PipelineConfig,
) -> tuple[np.ndarray, list[int], dict]:
    """Cuantiza en oscuro, tenue, adecuado y sobreexpuesto."""
    vacia = np.zeros((0, 0), dtype=np.uint8)
    if l_suavizado is None or l_suavizado.size == 0:
        return vacia, [], {"porcentajes_niveles": [0.0, 0.0, 0.0, 0.0]}

    minimo = int(l_suavizado.min())
    maximo = int(l_suavizado.max())
    otsu_crudos, _ = otsu_multinivel_numpy(l_suavizado, cfg.otsu_niveles)
    anclas = [cfg.l_oscuro_abs, cfg.l_tenue_abs, None]

    if minimo == maximo:
        if maximo == 0:
            niveles = np.zeros_like(l_suavizado, dtype=np.uint8)
            umbrales = [0, 0, 0]
            fuentes = ["caso_constante_negro"] * 3
        elif maximo == 255:
            niveles = np.full_like(l_suavizado, 3, dtype=np.uint8)
            umbrales = [255, 255, 255]
            fuentes = ["caso_constante_blanco"] * 3
        else:
            nivel = 0 if maximo < cfg.l_tenue_abs else 2
            niveles = np.full_like(l_suavizado, nivel, dtype=np.uint8)
            umbrales = [cfg.l_oscuro_abs, cfg.l_tenue_abs, maximo]
            fuentes = ["ancla_absoluta", "ancla_absoluta", "maximo_constante"]
    else:
        if len(otsu_crudos) == cfg.otsu_niveles:
            t1 = int((cfg.l_oscuro_abs + otsu_crudos[0]) // 2)
            t2 = int((cfg.l_tenue_abs + otsu_crudos[1]) // 2)
            t3 = int(max(otsu_crudos[2], cfg.l_tenue_abs))
            fuentes = [
                "promedio(ancla_oscuro, otsu1)",
                "promedio(ancla_tenue, otsu2)",
                "max(otsu3, ancla_tenue)",
            ]
        else:
            t1 = cfg.l_oscuro_abs
            t2 = cfg.l_tenue_abs
            t3 = int(max(cfg.l_tenue_abs + 1, (minimo + maximo) // 2))
            fuentes = ["ancla_fallback", "ancla_fallback", "rango_fallback"]

        umbrales = sorted(set([
            int(np.clip(t1, 0, 255)),
            int(np.clip(t2, 0, 255)),
            int(np.clip(t3, 0, 255)),
        ]))
        while len(umbrales) < 3:
            candidato = int(np.clip(cfg.l_oscuro_abs + len(umbrales) * 40, 0, 255))
            if candidato not in umbrales:
                umbrales.append(candidato)
            umbrales = sorted(umbrales)
        umbrales = umbrales[:3]

        niveles = np.zeros_like(l_suavizado, dtype=np.uint8)
        niveles[l_suavizado >= umbrales[0]] = 1
        niveles[l_suavizado >= umbrales[1]] = 2
        niveles[l_suavizado >= umbrales[2]] = 3

    cantidad = l_suavizado.size
    porcentajes = [
        100.0 * float(np.count_nonzero(niveles == i)) / float(cantidad)
        if cantidad > 0 else 0.0
        for i in range(4)
    ]

    suma = float(sum(porcentajes))
    if suma != 0:
        diferencia = 100.0 - suma
        porcentajes[3] += diferencia

    detalles = {
        "porcentajes_niveles": [round(p, 4) for p in porcentajes],
        "niveles_suma_pct": round(float(sum(porcentajes)), 4),
        "umbrales_otsu_crudos": otsu_crudos,
        "anclas_absolutas": anclas,
        "fuentes_umbrales_finales": fuentes,
    }
    return niveles, umbrales, detalles
