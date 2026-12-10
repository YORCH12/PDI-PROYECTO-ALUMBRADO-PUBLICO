"""
Sistema visual - Diagnóstico de alumbrado público nocturno
Interfaz gráfica (tkinter) sobre el pipeline de procesamiento digital de imágenes.

Requisitos:  pip install opencv-python numpy matplotlib
Ejecutar:    python sistema_visual_alumbrado.py
"""
import os
import csv
import glob
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import cv2
import numpy as np
import matplotlib

matplotlib.use("TkAgg")
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg


# ==============================================================================
# MÓDULO 1: PREPROCESAMIENTO E ILUMINACIÓN (Canal L CIELAB + Atenuación Sombras)
# ==============================================================================
def atenuar_sombras_y_extraer_luminancia(img_bgr: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """
    Paso 1 y 2 del diagrama:
    - Aísla el canal L (luminancia) del espacio CIELAB para que el color del
      pavimento o anuncios no afecte la medición de luz.
    - Atenúa sombras urbanas no uniformes mediante cierre morfológico (35x35).
    """
    lab = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2LAB)
    l_canal, a_canal, b_canal = cv2.split(lab)

    kernel_fondo = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (35, 35))
    fondo_estimado = cv2.morphologyEx(l_canal, cv2.MORPH_CLOSE, kernel_fondo)

    # Normalización de luminancia para atenuar sombras
    l_limpio = cv2.divide(l_canal, fondo_estimado, scale=255)
    lab_limpio = cv2.merge((l_limpio, a_canal, b_canal))
    img_limpia_bgr = cv2.cvtColor(lab_limpio, cv2.COLOR_LAB2BGR)
    gris_limpio = cv2.cvtColor(img_limpia_bgr, cv2.COLOR_BGR2GRAY)

    return img_limpia_bgr, gris_limpio


# ==============================================================================
# MÓDULO 2: DIAGNÓSTICO DE RUIDO Y FILTRADO ESPACIAL ADAPTATIVO (5x5)
# ==============================================================================
def diagnosticar_y_filtrar_ruido(gris: np.ndarray) -> tuple[np.ndarray, str, np.ndarray]:
    """
    Paso 3 y 4 del diagrama:
    - Analiza el histograma de 256 niveles.
    - Si detecta picos impulsivos en extremos (0 y 255), aplica Mediana 5x5
      (ruido sal y pimienta). De lo contrario, aplica Gaussiano 5x5.
    """
    hist = cv2.calcHist([gris], [0], None, [256], [0, 256]).flatten()
    proporcion_extremos = (hist[0] + hist[1] + hist[254] + hist[255]) / gris.size

    if proporcion_extremos > 0.015:
        tipo_ruido = "Sal y Pimienta (Mediana 5x5)"
        filtrada = cv2.medianBlur(gris, 5)
    else:
        tipo_ruido = "Gaussiano (Gaussiano 5x5)"
        filtrada = cv2.GaussianBlur(gris, (5, 5), 0)

    return filtrada, tipo_ruido, hist


# ==============================================================================
# MÓDULO 3: SEGMENTACIÓN OTSU + INVERSIÓN + COMPONENTES CONEXAS (8 VECINOS)
# ==============================================================================
def segmentar_otsu_y_componentes(img_filtrada: np.ndarray, area_minima: int = 100):
    """
    Paso 5 y 6 del diagrama:
    - Umbralización automática de Otsu + inversión.
    - Etiquetado de componentes conexas (conectividad 8) filtrando área >= 100 px.
    """
    umbral_otsu, otsu_bin = cv2.threshold(
        img_filtrada, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
    )
    otsu_invertida = cv2.bitwise_not(otsu_bin)

    # Usamos otsu_bin para aislar regiones luminosas activas (o otsu_invertida si
    # se desea analizar directamente las manchas de penumbra/oscuridad)
    num_labels, labels, stats, centroids = cv2.connectedComponentsWithStats(
        otsu_bin, connectivity=8
    )

    mascara_valida = np.zeros_like(otsu_bin, dtype=np.uint8)
    componentes_validas = []

    for i in range(1, num_labels):
        area = int(stats[i, cv2.CC_STAT_AREA])
        if area >= area_minima:
            mascara_valida[labels == i] = 255
            componentes_validas.append({
                "etiqueta": i,
                "area": area,
                "bbox": (
                    int(stats[i, cv2.CC_STAT_LEFT]),
                    int(stats[i, cv2.CC_STAT_TOP]),
                    int(stats[i, cv2.CC_STAT_WIDTH]),
                    int(stats[i, cv2.CC_STAT_HEIGHT]),
                ),
                "centroide": (float(centroids[i][0]), float(centroids[i][1])),
            })

    total_componentes_brutas = num_labels - 1
    return umbral_otsu, otsu_invertida, mascara_valida, componentes_validas, total_componentes_brutas


# ==============================================================================
# MÓDULO 4: TÉCNICA NUEVA 1 — TEXTURA GLCM EN NUMPY PURO (Sin scikit-image)
# ==============================================================================
def calcular_glcm_contraste_homogeneidad(gris: np.ndarray, mascara: np.ndarray, niveles: int = 16) -> tuple[float, float]:
    """
    Calcula la Matriz de Co-ocurrencia de Niveles de Gris (GLCM) horizontal (d=1, theta=0°)
    usando únicamente operaciones matriciales de NumPy sobre la región segmentada.
    Ecuaciones:
      - Contraste = sum_{i,j} P(i,j) * (i - j)^2
      - Homogeneidad = sum_{i,j} P(i,j) / (1 + |i - j|)
    """
    if np.sum(mascara > 0) == 0:
        return 0.0, 0.0

    gris_cuant = (gris.astype(np.float32) / 256.0 * niveles).astype(np.int32)
    gris_cuant = np.clip(gris_cuant, 0, niveles - 1)

    validos = (mascara[:, :-1] > 0) & (mascara[:, 1:] > 0)
    if np.sum(validos) == 0:
        return 0.0, 0.0

    pix_i = gris_cuant[:, :-1][validos]
    pix_j = gris_cuant[:, 1:][validos]

    glcm = np.zeros((niveles, niveles), dtype=np.float64)
    np.add.at(glcm, (pix_i, pix_j), 1.0)
    glcm = glcm + glcm.T  # Simetría
    suma_total = np.sum(glcm)
    if suma_total == 0:
        return 0.0, 0.0
    P = glcm / suma_total

    idx_i, idx_j = np.meshgrid(np.arange(niveles), np.arange(niveles), indexing="ij")
    contraste = float(np.sum(P * ((idx_i - idx_j) ** 2)))
    homogeneidad = float(np.sum(P / (1.0 + np.abs(idx_i - idx_j))))

    return round(contraste, 4), round(homogeneidad, 4)


# ==============================================================================
# MÓDULO 5: TÉCNICA NUEVA 2 — DESCRIPTORES DE FORMA Y EXTRACCIÓN CONSOLIDADA
# ==============================================================================
def extraer_caracteristicas(
    nombre_imagen: str,
    mascara_binaria: np.ndarray,
    imagen_gris: np.ndarray,
    componentes_validas: list,
    total_componentes_brutas: int,
    tipo_ruido: str,
    umbral_otsu: float
) -> dict:
    """
    Paso 4 del PDF: Consolida el vector de características cuantitativo por imagen
    combinando métricas de clase (área, perímetro, regiones) y técnicas investigadas
    (GLCM Contraste/Homogeneidad, Circularidad y Relación de Aspecto).
    """
    contornos, _ = cv2.findContours(mascara_binaria, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    perimetros = []
    circularidades = []
    aspect_ratios = []
    objetos_filtrados_forma = 0

    for cnt in contornos:
        area = cv2.contourArea(cnt)
        if area < 100:
            continue
        perimetro = cv2.arcLength(cnt, True)
        if perimetro == 0:
            continue

        circularidad = (4.0 * np.pi * area) / (perimetro ** 2)

        _, _, w, h = cv2.boundingRect(cnt)
        aspect_ratio = float(w) / float(h) if h > 0 else 0.0

        perimetros.append(perimetro)
        circularidades.append(circularidad)
        aspect_ratios.append(aspect_ratio)

        if 0.2 <= aspect_ratio <= 5.0:
            objetos_filtrados_forma += 1

    contraste_glcm, homogeneidad_glcm = calcular_glcm_contraste_homogeneidad(
        imagen_gris, mascara_binaria
    )

    area_total_px = int(np.sum(mascara_binaria > 0))
    porcentaje_iluminado = round((area_total_px / imagen_gris.size) * 100.0, 2)

    estado_alumbrado = (
        "ILUMINACION_ADECUADA"
        if objetos_filtrados_forma >= 3
        else "FALLA_ALUMBRADO_DETECTADA"
    )

    vector_caracteristicas = {
        "imagen": nombre_imagen,
        "diagnostico_ruido": tipo_ruido,
        "umbral_otsu": round(float(umbral_otsu), 2),
        "componentes_totales_8vecinos": total_componentes_brutas,
        "num_regiones_area_100px": len(componentes_validas),
        "objetos_validos_forma": objetos_filtrados_forma,
        "area_total_px": area_total_px,
        "porcentaje_area_iluminada": porcentaje_iluminado,
        "perimetro_promedio": round(float(np.mean(perimetros)), 2) if perimetros else 0.0,
        "circularidad_promedio": round(float(np.mean(circularidades)), 4) if circularidades else 0.0,
        "aspect_ratio_promedio": round(float(np.mean(aspect_ratios)), 4) if aspect_ratios else 0.0,
        "glcm_contraste": contraste_glcm,
        "glcm_homogeneidad": homogeneidad_glcm,
        "estado_alumbrado": estado_alumbrado,
    }
    return vector_caracteristicas


# ==============================================================================
# MÓDULO 6: SEGMENTACIÓN WATERSHED CON MARCADORES (Refinamiento de Fronteras)
# ==============================================================================
def segmentar_watershed_marcadores(img_bgr: np.ndarray, mascara_binaria: np.ndarray) -> np.ndarray:
    """
    Separa luminarias cercanas mediante transformada de distancia y Watershed.
    """
    assert mascara_binaria.dtype == np.uint8, "La máscara debe ser uint8"
    resultado = img_bgr.copy()
    if np.sum(mascara_binaria > 0) == 0:
        return resultado

    kernel = np.ones((3, 3), np.uint8)
    fondo_seguro = cv2.dilate(mascara_binaria, kernel, iterations=2)
    dist = cv2.distanceTransform(mascara_binaria, cv2.DIST_L2, 5)
    _, primer_plano = cv2.threshold(dist, 0.45 * dist.max(), 255, 0)
    primer_plano = np.uint8(primer_plano)

    desconocido = cv2.subtract(fondo_seguro, primer_plano)
    _, marcadores = cv2.connectedComponents(primer_plano)
    marcadores = marcadores.astype(np.int32) + 1
    marcadores[desconocido == 255] = 0

    marcadores = cv2.watershed(resultado, marcadores)
    resultado[marcadores == -1] = [0, 0, 255]
    return resultado


# ==============================================================================
# MÓDULO 7: EJECUCIÓN POR LOTE (Mínimo 5 imágenes) Y EXPORTACIÓN A CSV
# ==============================================================================
def procesar_imagen(img_bgr: np.ndarray, nombre: str, area_minima: int = 100) -> dict:
    """Ejecuta el pipeline completo sobre una imagen y devuelve todas las etapas."""
    img_sin_sombras, gris = atenuar_sombras_y_extraer_luminancia(img_bgr)
    img_filtrada, tipo_ruido, hist = diagnosticar_y_filtrar_ruido(gris)
    umbral_otsu, otsu_inv, mascara_valida, comp_validas, total_brutas = (
        segmentar_otsu_y_componentes(img_filtrada, area_minima=area_minima)
    )
    vector = extraer_caracteristicas(
        nombre_imagen=nombre,
        mascara_binaria=mascara_valida,
        imagen_gris=img_filtrada,
        componentes_validas=comp_validas,
        total_componentes_brutas=total_brutas,
        tipo_ruido=tipo_ruido,
        umbral_otsu=umbral_otsu,
    )
    img_ws = segmentar_watershed_marcadores(img_bgr, mascara_valida)
    for c in comp_validas:
        x, y, w, h = c["bbox"]
        cv2.rectangle(img_ws, (x, y), (x + w, y + h), (0, 255, 255), 2)

    return {
        "original": img_bgr,
        "sin_sombras": img_sin_sombras,
        "hist": hist,
        "tipo_ruido": tipo_ruido,
        "otsu_inv": otsu_inv,
        "umbral": umbral_otsu,
        "mascara": mascara_valida,
        "n_obj": len(comp_validas),
        "resultado": img_ws,
        "vector": vector,
    }


def ejecutar_pipeline_lote(
    carpeta_imagenes: str = "imagenes_prueba",
    archivo_csv: str = "caracteristicas_equipoX.csv",
    carpeta_salida: str = "resultados_pipeline",
):
    """Procesa todas las imágenes de una carpeta y exporta los vectores a CSV."""
    os.makedirs(carpeta_salida, exist_ok=True)
    rutas = []
    for ext in ("*.jpg", "*.jpeg", "*.png"):
        rutas.extend(glob.glob(os.path.join(carpeta_imagenes, ext)))
    rutas.sort()
    if not rutas:
        raise FileNotFoundError(f"No se encontraron imágenes en '{carpeta_imagenes}'.")

    dataset = []
    for ruta in rutas:
        nombre = os.path.basename(ruta)
        img = leer_imagen(ruta)
        if img is None:
            continue
        r = procesar_imagen(img, nombre)
        dataset.append(r["vector"])
        guardar_imagen(os.path.join(carpeta_salida, f"resultado_{nombre}"), r["resultado"])

    if dataset:
        with open(archivo_csv, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(dataset[0].keys()))
            w.writeheader()
            w.writerows(dataset)
    return dataset


# ==============================================================================
# UTILIDADES DE E/S (soportan rutas con acentos/ñ en Windows)
# ==============================================================================
def leer_imagen(ruta: str):
    try:
        datos = np.fromfile(ruta, dtype=np.uint8)
        return cv2.imdecode(datos, cv2.IMREAD_COLOR)
    except Exception:
        return None


def guardar_imagen(ruta: str, img: np.ndarray) -> bool:
    ext = os.path.splitext(ruta)[1] or ".png"
    ok, buf = cv2.imencode(ext, img)
    if ok:
        buf.tofile(ruta)
    return ok


# ==============================================================================
# INTERFAZ GRÁFICA
# ==============================================================================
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
    "falla": "#FF6B6B",
}

EQUIPO = ("Equipo 5 \n" 
        " Integrado por: Jorge Samuel Mendoza Domínguez, Márquez Rosas José Humberto, "
          "Montes Martínez William Emir, Rábago Díaz Denzel Emmanuel")

ETIQUETAS = {
    "imagen": "Imagen",
    "diagnostico_ruido": "Diagnóstico de ruido",
    "umbral_otsu": "Umbral de Otsu",
    "componentes_totales_8vecinos": "Componentes totales (8 vecinos)",
    "num_regiones_area_100px": "Regiones con área mínima",
    "objetos_validos_forma": "Objetos válidos por forma",
    "area_total_px": "Área total (px)",
    "porcentaje_area_iluminada": "Área iluminada (%)",
    "perimetro_promedio": "Perímetro promedio",
    "circularidad_promedio": "Circularidad promedio",
    "aspect_ratio_promedio": "Relación de aspecto promedio",
    "glcm_contraste": "GLCM contraste",
    "glcm_homogeneidad": "GLCM homogeneidad",
    "estado_alumbrado": "Estado del alumbrado",
}


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Diagnóstico de alumbrado público nocturno")
        self.geometry("1280x800")
        self.minsize(1000, 650)
        self.configure(bg=C["bg"])

        self.ruta = None
        self.img = None
        self.res = None
        self.area_var = tk.IntVar(value=100)

        self._estilos()
        self._header()
        self._cuerpo()
        self._footer()
        self._dibujar_vacio()

    # ---------- estilos ----------
    def _estilos(self):
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure("TNotebook", background=C["bg"], borderwidth=0)
        s.configure("TNotebook.Tab", background=C["panel"], foreground=C["claro"],
                    padding=(18, 8), borderwidth=0, font=("Segoe UI", 10, "bold"))
        s.map("TNotebook.Tab",
              background=[("selected", C["acento"])],
              foreground=[("selected", "#FFFFFF")])
        s.configure("Treeview", background=C["panel"], fieldbackground=C["panel"],
                    foreground=C["texto"], rowheight=30, borderwidth=0, font=("Segoe UI", 10))
        s.configure("Treeview.Heading", background=C["panel2"], foreground=C["claro"],
                    font=("Segoe UI", 10, "bold"), borderwidth=0)
        s.map("Treeview", background=[("selected", C["panel2"])])
        s.configure("Vertical.TScrollbar", background=C["panel2"], troughcolor=C["panel"],
                    bordercolor=C["panel"], arrowcolor=C["claro"])
        s.configure("Horizontal.TScale", background=C["panel"], troughcolor=C["panel2"])

    # ---------- encabezado ----------
    def _header(self):
        h = tk.Frame(self, bg=C["panel"], height=74)
        h.pack(fill="x")
        h.pack_propagate(False)
        tk.Frame(h, bg=C["acento"], width=6).pack(side="left", fill="y")
        caja = tk.Frame(h, bg=C["panel"])
        caja.pack(side="left", padx=18)
        tk.Label(caja, text="Diagnóstico de alumbrado público nocturno", bg=C["panel"],
                 fg=C["texto"], font=("Segoe UI", 18, "bold")).pack(anchor="w", pady=(10, 0))
        tk.Label(caja, text="Procesamiento digital de imágenes · CIELAB · Otsu · GLCM · Watershed",
                 bg=C["panel"], fg=C["claro"], font=("Segoe UI", 10)).pack(anchor="w")

    # ---------- cuerpo ----------
    def _boton(self, padre, texto, comando, primario=False):
        bg = C["acento"] if primario else C["panel2"]
        hover = C["acento_h"] if primario else C["borde"]
        b = tk.Button(padre, text=texto, command=comando, bg=bg, fg="#FFFFFF",
                      activebackground=hover, activeforeground="#FFFFFF", relief="flat",
                      bd=0, cursor="hand2", font=("Segoe UI", 11, "bold"), pady=11)
        b.bind("<Enter>", lambda e: b.configure(bg=hover))
        b.bind("<Leave>", lambda e: b.configure(bg=bg))
        b.pack(fill="x", padx=16, pady=5)
        return b

    def _cuerpo(self):
        cuerpo = tk.Frame(self, bg=C["bg"])
        cuerpo.pack(fill="both", expand=True, padx=14, pady=12)

        # barra lateral
        lat = tk.Frame(cuerpo, bg=C["panel"], width=270)
        lat.pack(side="left", fill="y")
        lat.pack_propagate(False)

        tk.Label(lat, text="CONTROLES", bg=C["panel"], fg=C["tenue"],
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=16, pady=(16, 6))
        self._boton(lat, "📂  Cargar imagen", self.cargar_imagen, primario=True)
        self.btn_proc = self._boton(lat, "⚙  Procesar", self.procesar)
        self._boton(lat, "💾  Guardar resultado", self.guardar_resultado)
        self._boton(lat, "📄  Agregar al CSV", self.exportar_csv)

        tk.Frame(lat, bg=C["borde"], height=1).pack(fill="x", padx=16, pady=14)
        tk.Label(lat, text="ÁREA MÍNIMA DE REGIÓN (px)", bg=C["panel"], fg=C["tenue"],
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=16)
        fila = tk.Frame(lat, bg=C["panel"])
        fila.pack(fill="x", padx=16, pady=6)
        self.lbl_area = tk.Label(fila, text="100", bg=C["panel"], fg=C["texto"],
                                 font=("Segoe UI", 12, "bold"), width=5)
        self.lbl_area.pack(side="right")
        ttk.Scale(fila, from_=10, to=1000, variable=self.area_var, orient="horizontal",
                  command=lambda v: self.lbl_area.config(text=str(int(float(v))))
                  ).pack(side="left", fill="x", expand=True)

        tk.Frame(lat, bg=C["borde"], height=1).pack(fill="x", padx=16, pady=14)
        tk.Label(lat, text="DIAGNÓSTICO", bg=C["panel"], fg=C["tenue"],
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=16)
        self.lbl_estado = tk.Label(lat, text="—", bg=C["panel2"], fg=C["claro"],
                                   font=("Segoe UI", 11, "bold"), pady=12, wraplength=230)
        self.lbl_estado.pack(fill="x", padx=16, pady=8)
        self.lbl_info = tk.Label(lat, text="Carga una imagen nocturna\npara comenzar.",
                                 bg=C["panel"], fg=C["tenue"], font=("Segoe UI", 9),
                                 justify="left", wraplength=230)
        self.lbl_info.pack(anchor="w", padx=16, pady=4)

        # pestañas
        self.nb = ttk.Notebook(cuerpo)
        self.nb.pack(side="left", fill="both", expand=True, padx=(12, 0))

        t1 = tk.Frame(self.nb, bg=C["bg"])
        t2 = tk.Frame(self.nb, bg=C["bg"])
        t3 = tk.Frame(self.nb, bg=C["bg"])
        self.nb.add(t1, text="  Etapas del pipeline  ")
        self.nb.add(t2, text="  Resultado final  ")
        self.nb.add(t3, text="  Características  ")

        self.fig1 = Figure(facecolor=C["bg"])
        self.axes = self.fig1.subplots(2, 3).flatten()
        self.cv1 = FigureCanvasTkAgg(self.fig1, master=t1)
        self.cv1.get_tk_widget().pack(fill="both", expand=True)

        self.fig2 = Figure(facecolor=C["bg"])
        self.ax2 = self.fig2.add_subplot(111)
        self.cv2 = FigureCanvasTkAgg(self.fig2, master=t2)
        self.cv2.get_tk_widget().pack(fill="both", expand=True)

        self.tabla = ttk.Treeview(t3, columns=("valor",), show="tree headings")
        self.tabla.heading("#0", text="Característica")
        self.tabla.heading("valor", text="Valor")
        self.tabla.column("#0", width=320, anchor="w")
        self.tabla.column("valor", width=400, anchor="w")
        self.tabla.pack(fill="both", expand=True, padx=2, pady=2)

    # ---------- pie ----------
    def _footer(self):
        f = tk.Frame(self, bg=C["panel"])
        f.pack(fill="x", side="bottom")
        tk.Label(f, text=EQUIPO, bg=C["panel"], fg=C["tenue"],
                 font=("Segoe UI", 8)).pack(pady=6)

    # ---------- dibujo ----------
    def _estilo_ax(self, ax, titulo):
        ax.set_facecolor(C["panel"])
        ax.set_title(titulo, color=C["claro"], fontsize=10, pad=8)
        for sp in ax.spines.values():
            sp.set_color(C["borde"])

    def _dibujar_vacio(self):
        titulos = ["1. Original nocturna", "2. Atenuación sombras (CIELAB)", "3. Histograma",
                   "4. Otsu + inversión", "5. Componentes conexas", "6. Watershed + detección"]
        for ax, t in zip(self.axes, titulos):
            ax.clear()
            self._estilo_ax(ax, t)
            ax.set_xticks([])
            ax.set_yticks([])
            ax.text(0.5, 0.5, "sin imagen", color=C["tenue"], ha="center", va="center",
                    transform=ax.transAxes, fontsize=10)
        self.fig1.tight_layout(pad=1.5)
        self.cv1.draw()

        self.ax2.clear()
        self._estilo_ax(self.ax2, "Resultado final")
        self.ax2.set_xticks([])
        self.ax2.set_yticks([])
        self.ax2.text(0.5, 0.5, "Carga una imagen y presiona «Procesar»", color=C["tenue"],
                      ha="center", va="center", transform=self.ax2.transAxes, fontsize=12)
        self.fig2.tight_layout(pad=1.5)
        self.cv2.draw()

    def _dibujar_resultados(self, r):
        rgb = lambda im: cv2.cvtColor(im, cv2.COLOR_BGR2RGB)
        a = self.axes
        for ax in a:
            ax.clear()

        self._estilo_ax(a[0], "1. Original nocturna")
        a[0].imshow(rgb(r["original"]))
        self._estilo_ax(a[1], "2. Atenuación sombras (CIELAB)")
        a[1].imshow(rgb(r["sin_sombras"]))

        self._estilo_ax(a[2], f"3. Histograma · {r['tipo_ruido']}")
        a[2].plot(r["hist"], color=C["acento_h"], linewidth=1.4)
        a[2].fill_between(range(256), r["hist"], color=C["acento"], alpha=0.35)
        a[2].tick_params(colors=C["tenue"], labelsize=8)
        a[2].set_xlim(0, 255)

        self._estilo_ax(a[3], f"4. Otsu + inversión (T={int(r['umbral'])})")
        a[3].imshow(r["otsu_inv"], cmap="gray")
        self._estilo_ax(a[4], f"5. Comp. conexas ≥ área mín. ({r['n_obj']} obj)")
        a[4].imshow(r["mascara"], cmap="gray")
        self._estilo_ax(a[5], "6. Watershed + detección final")
        a[5].imshow(rgb(r["resultado"]))

        for i, ax in enumerate(a):
            if i != 2:
                ax.set_xticks([])
                ax.set_yticks([])
        self.fig1.tight_layout(pad=1.5)
        self.cv1.draw()

        self.ax2.clear()
        self._estilo_ax(self.ax2, f"Resultado final · {r['vector']['imagen']}")
        self.ax2.imshow(rgb(r["resultado"]))
        self.ax2.set_xticks([])
        self.ax2.set_yticks([])
        self.fig2.tight_layout(pad=1.5)
        self.cv2.draw()

        self.tabla.delete(*self.tabla.get_children())
        for k, v in r["vector"].items():
            self.tabla.insert("", "end", text=ETIQUETAS.get(k, k), values=(v,))

        ok = r["vector"]["estado_alumbrado"] == "ILUMINACION_ADECUADA"
        self.lbl_estado.config(
            text="✔ ILUMINACIÓN ADECUADA" if ok else "⚠ FALLA DE ALUMBRADO DETECTADA",
            fg=C["ok"] if ok else C["falla"])
        self.lbl_info.config(
            text=f"{r['vector']['objetos_validos_forma']} luminarias válidas\n"
                 f"{r['vector']['porcentaje_area_iluminada']} % del área iluminada")

    # ---------- acciones ----------
    def cargar_imagen(self):
        ruta = filedialog.askopenfilename(
            title="Selecciona una imagen nocturna",
            filetypes=[("Imágenes", "*.jpg *.jpeg *.png *.bmp"), ("Todos", "*.*")])
        if not ruta:
            return
        img = leer_imagen(ruta)
        if img is None:
            messagebox.showerror("Error", "No se pudo leer la imagen seleccionada.")
            return
        self.ruta, self.img, self.res = ruta, img, None
        self.lbl_estado.config(text="Imagen cargada", fg=C["claro"])
        h, w = img.shape[:2]
        self.lbl_info.config(text=f"{os.path.basename(ruta)}\n{w} × {h} px\nPresiona «Procesar».")
        self.tabla.delete(*self.tabla.get_children())

        # vista previa de la original
        ax = self.axes[0]
        ax.clear()
        self._estilo_ax(ax, "1. Original nocturna")
        ax.imshow(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
        ax.set_xticks([])
        ax.set_yticks([])
        self.cv1.draw()

    def procesar(self):
        if self.img is None:
            messagebox.showinfo("Aviso", "Primero carga una imagen.")
            return
        self.config(cursor="watch")
        self.update_idletasks()
        try:
            self.res = procesar_imagen(self.img, os.path.basename(self.ruta),
                                       area_minima=int(self.area_var.get()))
            self._dibujar_resultados(self.res)
        except Exception as e:
            messagebox.showerror("Error al procesar", str(e))
        finally:
            self.config(cursor="")

    def guardar_resultado(self):
        if self.res is None:
            messagebox.showinfo("Aviso", "Procesa una imagen antes de guardar.")
            return
        base = os.path.splitext(os.path.basename(self.ruta))[0]
        destino = filedialog.asksaveasfilename(
            defaultextension=".png", initialfile=f"resultado_{base}.png",
            filetypes=[("PNG", "*.png"), ("JPEG", "*.jpg")])
        if destino and guardar_imagen(destino, self.res["resultado"]):
            messagebox.showinfo("Listo", "Imagen de resultado guardada.")

    def exportar_csv(self):
        if self.res is None:
            messagebox.showinfo("Aviso", "Procesa una imagen antes de exportar.")
            return
        destino = filedialog.asksaveasfilename(
            defaultextension=".csv", initialfile="caracteristicas_equipo5.csv",
            confirmoverwrite=False, filetypes=[("CSV", "*.csv")])
        if not destino:
            return
        existe = os.path.exists(destino) and os.path.getsize(destino) > 0
        with open(destino, "a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(self.res["vector"].keys()))
            if not existe:
                w.writeheader()
            w.writerow(self.res["vector"])
        messagebox.showinfo("Listo", "Vector de características agregado al CSV.")


if __name__ == "__main__":
    App().mainloop()