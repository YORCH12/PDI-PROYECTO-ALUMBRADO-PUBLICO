"""Interfaz grafica (Tkinter + Matplotlib) para diagnosticar imagenes de alumbrado.

Flujo: agregar imagenes (o una carpeta) -> opcionalmente dibujar la zona
transitable (ROI) -> diagnosticar una o todas -> revisar resumen, etapas y mapa
de riesgo -> exportar CSV / mapas. Toda la logica de PDI vive en `alumbrado`.
"""
import os
import tkinter as tk
from dataclasses import replace
from tkinter import filedialog, messagebox, ttk

import cv2
import matplotlib
import numpy as np

matplotlib.use("TkAgg")
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

from ..config import PipelineConfig  # noqa: E402
from ..exportacion import agregar_filas_csv, construir_vector, encabezado_compatible  # noqa: E402
from ..io_imagen import guardar_imagen, preparar_imagen  # noqa: E402
from ..lote import EXTENSIONES, SUFIJO_RESULTADO, listar_imagenes  # noqa: E402
from ..pipeline import leer_imagen, procesar_imagen  # noqa: E402
from .tema import C, EQUIPO, ESTADOS, ETIQUETAS, FUENTE, ICONOS, ZONAS_LUZ  # noqa: E402


TITULOS_PANELES = [
    "1. Original nocturna",
    "2. Luminancia L (CIELAB)",
    "3. Histograma L + umbrales",
    "4. Niveles de luz (4)",
    "5. Luz en zona transitable",
    "6. Luminarias candidatas",
]
COLUMNAS_RESUMEN = (
    ("estado", "Estado", 190),
    ("transitable", "Transitable %", 95),
    ("oscuro", "Oscuro %", 80),
    ("riesgo", "Riesgo", 70),
    ("luminarias", "Luminarias", 80),
    ("roi", "ROI", 45),
    ("tiempo", "Tiempo s", 70),
)


def _a_rgb(imagen: np.ndarray) -> np.ndarray:
    if imagen.ndim == 2:
        return cv2.cvtColor(imagen, cv2.COLOR_GRAY2RGB)
    return cv2.cvtColor(imagen, cv2.COLOR_BGR2RGB)


def _contornos(mascara: np.ndarray) -> list:
    contornos, _ = cv2.findContours(
        np.where(mascara > 0, 255, 0).astype(np.uint8),
        cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE,
    )
    return contornos


def preparar_paneles(resultado) -> dict:
    """Convierte un ResultadoPipeline en las imagenes RGB/datos que dibuja la UI.

    Funcion pura (sin Tk) para poder probarla sin entorno grafico.
    """
    o = resultado.imagenes_intermedias
    original = resultado.bgr_original
    hist = np.bincount(o["l_original"].ravel(), minlength=256)[:256]

    niveles = o["niveles"]
    evaluable = o.get("transitable_evaluable", o["transitable"]) > 0
    sombra = o.get("sombra_oclusion", np.zeros_like(niveles)) > 0
    capas = {
        "adecuado": evaluable & (niveles >= 2),
        "tenue": evaluable & (niveles == 1),
        "oscuro": evaluable & (niveles == 0),
        "sombra": sombra,
        "excluido": o["exclusion"] > 0,
    }
    zonas = (0.45 * original).astype(np.uint8)
    for clave, rgb, _ in ZONAS_LUZ:
        mascara = capas[clave]
        color = np.array(rgb[::-1], dtype=np.float32)
        if clave == "excluido":  # semitransparente: se sigue viendo que es arbol/techo
            zonas[mascara] = (0.5 * original[mascara] + 0.5 * color).astype(np.uint8)
        else:
            zonas[mascara] = color.astype(np.uint8)

    candidatos = original.copy()
    cv2.drawContours(candidatos, _contornos(o["candidatos_descartados"]), -1, (150, 150, 150), 1)
    cv2.drawContours(candidatos, _contornos(o["candidatos"]), -1, (0, 255, 255), 2)

    riesgo = o["mapa_riesgo"].copy()
    cv2.drawContours(riesgo, _contornos(o["transitable"]), -1, (255, 255, 255), 1)
    cv2.drawContours(riesgo, _contornos(o["candidatos"]), -1, (255, 255, 0), 2)
    if resultado.roi is not None:
        cv2.polylines(riesgo, [np.asarray(resultado.roi, np.int32)], True, (255, 0, 255), 2)

    return {
        "paneles": [
            _a_rgb(original),
            _a_rgb(o["mapa_calor"]),
            None,  # histograma: se dibuja como curva
            o["niveles"],
            _a_rgb(zonas),
            _a_rgb(candidatos),
        ],
        "hist": hist,
        "umbrales": list(resultado.metricas.get("umbrales_niveles", [])),
        "resultado_rgb": _a_rgb(riesgo),
        "resultado_bgr": riesgo,
    }


class App(tk.Tk):
    def __init__(self, rutas_iniciales=None):
        super().__init__()
        self.title("Diagnóstico de alumbrado público nocturno")
        self.geometry("1400x900")
        self.minsize(1150, 820)
        self.configure(bg=C["bg"])

        # Cada elemento: ruta, nombre, img (original), vista (preparada), roi, res.
        self.items = []
        self.actual = None
        self.roi_puntos = []
        self.en_proceso = False
        self._sliders = []

        base = PipelineConfig()
        self.area_var = tk.IntVar(value=base.area_min_px_ref)
        self.apertura_var = tk.IntVar(value=base.apertura)
        self.sigma_var = tk.DoubleVar(value=base.sigma_base)
        self.cobertura_var = tk.DoubleVar(value=base.cobertura_oscura_parcial_pct)
        self.distancia_var = tk.DoubleVar(value=base.distancia_max_luminaria_px)

        self._estilos()
        self._header()
        self._cuerpo()
        self._footer()
        self._dibujar_vacio()
        self.bind("<Delete>", lambda e: self.quitar_imagen())
        self.bind("<BackSpace>", lambda e: self.quitar_imagen())

        if rutas_iniciales:
            self.after(100, lambda: self._agregar_rutas(rutas_iniciales))

    # ================= estilos y estructura =================
    def _estilos(self):
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure(".", background=C["bg"], foreground=C["texto"], font=(FUENTE, 11),
                    bordercolor=C["borde"], lightcolor=C["panel2"], darkcolor=C["panel2"])
        s.configure("TNotebook", background=C["bg"], borderwidth=0, tabmargins=(0, 0, 0, 0))
        s.configure("TNotebook.Tab", background=C["panel"], foreground=C["tenue"],
                    padding=(16, 8), borderwidth=0, font=(FUENTE, 11, "bold"))
        s.map("TNotebook.Tab",
              background=[("selected", C["panel2"]), ("active", C["panel2"])],
              foreground=[("selected", C["texto"]), ("active", C["texto"])],
              lightcolor=[("selected", C["acento"])])
        s.configure("Treeview", background=C["panel"], fieldbackground=C["panel"],
                    foreground=C["texto"], rowheight=28, borderwidth=0, font=(FUENTE, 11))
        s.configure("Treeview.Heading", background=C["panel2"], foreground=C["claro"],
                    font=(FUENTE, 11, "bold"), borderwidth=0, relief="flat")
        s.map("Treeview", background=[("selected", C["acento"])],
              foreground=[("selected", "#FFFFFF")])
        s.map("Treeview.Heading", background=[("active", C["borde"])])
        s.configure("Horizontal.TScale", background=C["panel"], troughcolor=C["panel2"],
                    bordercolor=C["borde"], lightcolor=C["borde"], darkcolor=C["borde"])
        s.map("Horizontal.TScale", background=[("active", C["borde"])])
        s.configure("Vertical.TScrollbar", background=C["panel2"], troughcolor=C["panel"],
                    bordercolor=C["panel"], arrowcolor=C["tenue"], lightcolor=C["panel2"],
                    darkcolor=C["panel2"])
        s.map("Vertical.TScrollbar", background=[("active", C["borde"])])
        s.configure("Horizontal.TProgressbar", background=C["acento"], troughcolor=C["panel2"],
                    bordercolor=C["panel"], lightcolor=C["acento"], darkcolor=C["acento"])

    def _header(self):
        h = tk.Frame(self, bg=C["panel"], height=62)
        h.pack(fill="x")
        h.pack_propagate(False)
        tk.Frame(h, bg=C["acento"], width=4).pack(side="left", fill="y")
        caja = tk.Frame(h, bg=C["panel"])
        caja.pack(side="left", padx=18)
        tk.Label(caja, text="Diagnóstico de alumbrado público nocturno", bg=C["panel"],
                 fg=C["texto"], font=(FUENTE, 18, "bold")).pack(anchor="w", pady=(8, 0))
        tk.Label(caja, text="CIELAB · Otsu multinivel · Top-hat · Morfología · Watershed",
                 bg=C["panel"], fg=C["tenue"], font=(FUENTE, 11)).pack(anchor="w")
        tk.Frame(self, bg=C["borde"], height=1).pack(fill="x")

    def _crear_boton(self, padre, texto, comando, primario=False):
        """Boton plano hecho con Label: en macOS tk.Button ignora el color de fondo."""
        bg = C["acento"] if primario else C["panel2"]
        hover = C["acento_h"] if primario else C["borde"]
        b = tk.Label(padre, text=texto, bg=bg, fg="#FFFFFF" if primario else C["texto"],
                     font=(FUENTE, 11, "bold"), pady=8, padx=10, cursor="hand2",
                     highlightthickness=1, highlightbackground=C["borde"])
        b.bind("<Enter>", lambda e: b.configure(bg=hover))
        b.bind("<Leave>", lambda e: b.configure(bg=bg))
        b.bind("<ButtonRelease-1>", lambda e: comando())
        return b

    def _boton(self, padre, texto, comando, primario=False, **grid):
        b = self._crear_boton(padre, texto, comando, primario)
        if grid:
            b.grid(sticky="ew", padx=3, pady=3, **grid)
        else:
            b.pack(fill="x", padx=14, pady=3)
        return b

    def _titulo(self, padre, texto):
        tk.Label(padre, text=texto, bg=C["panel"], fg=C["tenue"],
                 font=(FUENTE, 10, "bold")).pack(anchor="w", padx=14, pady=(14, 4))

    def _slider(self, padre, texto, variable, minimo, maximo, decimales=0):
        fila = tk.Frame(padre, bg=C["panel"])
        fila.pack(fill="x", padx=14, pady=(4, 0))
        tk.Label(fila, text=texto, bg=C["panel"], fg=C["claro"],
                 font=(FUENTE, 10)).pack(side="left")
        formato = "{:.%df}" % decimales
        etiqueta = tk.Label(fila, text=formato.format(variable.get()), bg=C["panel"],
                            fg=C["texto"], font=(FUENTE, 10, "bold"))
        etiqueta.pack(side="right")
        ttk.Scale(padre, from_=minimo, to=maximo, variable=variable, orient="horizontal",
                  command=lambda v: etiqueta.config(text=formato.format(float(v)))
                  ).pack(fill="x", padx=14, pady=(2, 2))
        self._sliders.append((variable, etiqueta, formato))

    def _cuerpo(self):
        cuerpo = tk.Frame(self, bg=C["bg"])
        cuerpo.pack(fill="both", expand=True, padx=12, pady=10)

        lat = tk.Frame(cuerpo, bg=C["panel"], width=330,
                       highlightthickness=1, highlightbackground=C["borde"])
        lat.pack(side="left", fill="y")
        lat.pack_propagate(False)

        # --- imagenes ---
        self._titulo(lat, "IMÁGENES")
        botones = tk.Frame(lat, bg=C["panel"])
        botones.pack(fill="x", padx=11)
        botones.columnconfigure((0, 1), weight=1, uniform="col")
        self._boton(botones, "Agregar imágenes", self.agregar_imagenes, primario=True, row=0, column=0)
        self._boton(botones, "Agregar carpeta", self.agregar_carpeta, primario=True, row=0, column=1)

        marco_lista = tk.Frame(lat, bg=C["panel2"], highlightthickness=1,
                               highlightbackground=C["borde"])
        marco_lista.pack(fill="x", padx=14, pady=(6, 4))
        self.lista = tk.Listbox(
            marco_lista, height=6, bg=C["panel2"], fg=C["texto"], selectbackground=C["acento"],
            selectforeground="#FFFFFF", highlightthickness=0, bd=0, font=(FUENTE, 11),
            activestyle="none", exportselection=False)
        barra = ttk.Scrollbar(marco_lista, orient="vertical", command=self.lista.yview)
        self.lista.configure(yscrollcommand=barra.set)
        self.lista.pack(side="left", fill="both", expand=True, padx=(6, 0), pady=4)
        barra.pack(side="right", fill="y")
        self.lista.bind("<<ListboxSelect>>", lambda e: self._al_seleccionar())

        acciones = tk.Frame(lat, bg=C["panel"])
        acciones.pack(fill="x", padx=11)
        acciones.columnconfigure((0, 1), weight=1, uniform="col")
        self._boton(acciones, "Diagnosticar", self.diagnosticar_actual, row=0, column=0)
        self._boton(acciones, "Diagnosticar todas", self.diagnosticar_todas, row=0, column=1)
        self._boton(acciones, "Quitar", self.quitar_imagen, row=1, column=0)
        self._boton(acciones, "Limpiar lista", self.limpiar_lista, row=1, column=1)

        # --- parametros ---
        self._titulo(lat, "PARÁMETROS")
        self._slider(lat, "Área mínima de luminaria (px)", self.area_var, 5, 300)
        self._slider(lat, "Apertura morfológica (px)", self.apertura_var, 3, 21)
        self._slider(lat, "Sigma de suavizado", self.sigma_var, 0.5, 5.0, decimales=2)
        self._slider(lat, "Cobertura oscura parcial (%)", self.cobertura_var, 5.0, 50.0, decimales=1)
        self._slider(lat, "Distancia máx. a luminaria (px)", self.distancia_var, 40, 400)
        restaurar = tk.Frame(lat, bg=C["panel"])
        restaurar.pack(fill="x", padx=11, pady=(6, 0))
        restaurar.columnconfigure(0, weight=1)
        self._boton(restaurar, "Restaurar valores", self.restaurar_parametros, row=0, column=0)

        # --- exportar ---
        self._titulo(lat, "EXPORTAR")
        exportar = tk.Frame(lat, bg=C["panel"])
        exportar.pack(fill="x", padx=11)
        exportar.columnconfigure((0, 1), weight=1, uniform="col")
        self._boton(exportar, "Exportar CSV", self.exportar_csv, row=0, column=0)
        self._boton(exportar, "Mapas de riesgo", self.guardar_resultados, row=0, column=1)

        # --- estado ---
        self.lbl_estado = tk.Label(lat, text="Sin imagen", bg=C["panel2"], fg=C["claro"],
                                   font=(FUENTE, 12, "bold"), pady=10, wraplength=290,
                                   highlightthickness=1, highlightbackground=C["borde"])
        self.lbl_estado.pack(fill="x", padx=14, pady=(16, 6))
        self.lbl_info = tk.Label(lat, text="Agrega imágenes nocturnas para comenzar.",
                                 bg=C["panel"], fg=C["tenue"], font=(FUENTE, 10),
                                 justify="left", wraplength=295)
        self.lbl_info.pack(anchor="w", padx=14)
        self.progreso = ttk.Progressbar(lat, mode="determinate")

        # --- pestañas ---
        self.nb = ttk.Notebook(cuerpo)
        self.nb.pack(side="left", fill="both", expand=True, padx=(12, 0))
        t_resumen, t_etapas, t_riesgo, t_vector, t_roi = (tk.Frame(self.nb, bg=C["bg"]) for _ in range(5))
        self.nb.add(t_resumen, text="  Resumen  ")
        self.nb.add(t_etapas, text="  Etapas  ")
        self.nb.add(t_riesgo, text="  Mapa de riesgo  ")
        self.nb.add(t_vector, text="  Características  ")
        self.nb.add(t_roi, text="  Zona transitable (ROI)  ")
        self.tab_etapas, self.tab_roi = t_etapas, t_roi

        self.resumen = ttk.Treeview(t_resumen, columns=[c[0] for c in COLUMNAS_RESUMEN],
                                    show="tree headings")
        self.resumen.heading("#0", text="Imagen")
        self.resumen.column("#0", width=200, anchor="w")
        for clave, texto, ancho in COLUMNAS_RESUMEN:
            self.resumen.heading(clave, text=texto)
            self.resumen.column(clave, width=ancho, anchor="center")
        self.resumen.pack(fill="both", expand=True, padx=2, pady=2)
        self.resumen.bind("<Double-1>", lambda e: self._abrir_desde_resumen())
        for estado, (_, color) in ESTADOS.items():
            self.resumen.tag_configure(estado, foreground=C[color])

        self.fig1 = Figure(facecolor=C["bg"])
        self.axes = self.fig1.subplots(2, 3).flatten()
        self.cv1 = FigureCanvasTkAgg(self.fig1, master=t_etapas)
        self.cv1.get_tk_widget().pack(fill="both", expand=True)

        self.fig2 = Figure(facecolor=C["bg"])
        self.ax2 = self.fig2.add_subplot(111)
        self.cv2 = FigureCanvasTkAgg(self.fig2, master=t_riesgo)
        self.cv2.get_tk_widget().pack(fill="both", expand=True)

        self.tabla = ttk.Treeview(t_vector, columns=("valor",), show="tree headings")
        self.tabla.heading("#0", text="Característica")
        self.tabla.heading("valor", text="Valor")
        self.tabla.column("#0", width=340, anchor="w")
        self.tabla.column("valor", width=380, anchor="w")
        self.tabla.pack(fill="both", expand=True, padx=2, pady=2)

        barra_roi = tk.Frame(t_roi, bg=C["bg"])
        barra_roi.pack(fill="x", pady=(6, 2))
        for texto, comando in (("Limpiar ROI", self.limpiar_roi), ("Deshacer vértice", self.deshacer_vertice),
                               ("Cerrar polígono", self.cerrar_roi)):
            self._crear_boton(barra_roi, texto, comando).pack(side="right", padx=3)
        tk.Label(barra_roi, bg=C["bg"], fg=C["claro"], font=(FUENTE, 10), justify="left",
                 wraplength=560,
                 text="Clic izquierdo: agregar vértice. Clic derecho o «Cerrar polígono»: terminar. "
                      "Con ROI, el diagnóstico usa esa zona en lugar de la detección automática."
                 ).pack(side="left", padx=6)
        self.fig_roi = Figure(facecolor=C["bg"])
        self.ax_roi = self.fig_roi.add_subplot(111)
        self.cv_roi = FigureCanvasTkAgg(self.fig_roi, master=t_roi)
        self.cv_roi.get_tk_widget().pack(fill="both", expand=True)
        self.cv_roi.mpl_connect("button_press_event", self._clic_roi)

    def _footer(self):
        f = tk.Frame(self, bg=C["panel"])
        f.pack(fill="x", side="bottom")
        tk.Frame(f, bg=C["borde"], height=1).pack(fill="x")
        tk.Label(f, text=EQUIPO, bg=C["panel"], fg=C["tenue"],
                 font=(FUENTE, 10)).pack(pady=5)

    # ================= dibujo =================
    def _estilo_ax(self, ax, titulo):
        ax.set_facecolor(C["panel"])
        ax.set_title(titulo, color=C["claro"], fontsize=10, pad=8)
        for sp in ax.spines.values():
            sp.set_color(C["borde"])

    def _mensaje(self, ax, titulo, texto):
        ax.clear()
        self._estilo_ax(ax, titulo)
        ax.set_xticks([])
        ax.set_yticks([])
        ax.text(0.5, 0.5, texto, color=C["tenue"], ha="center", va="center",
                transform=ax.transAxes, fontsize=10)

    def _dibujar_vacio(self):
        for ax, t in zip(self.axes, TITULOS_PANELES):
            self._mensaje(ax, t, "sin diagnóstico")
        self.fig1.tight_layout(pad=1.5)
        self.cv1.draw()
        self._mensaje(self.ax2, "Mapa de riesgo", "Selecciona una imagen y presiona «Diagnosticar»")
        self.fig2.tight_layout(pad=1.5)
        self.cv2.draw()
        self._dibujar_roi()

    def _dibujar_resultados(self, res):
        datos = res["paneles"]
        a = self.axes
        for ax, titulo, panel in zip(a, TITULOS_PANELES, datos["paneles"]):
            ax.clear()
            self._estilo_ax(ax, titulo)
            if panel is None:
                continue
            if panel.ndim == 2:  # niveles 0..3
                ax.imshow(panel, cmap="inferno", vmin=0, vmax=3)
            else:
                ax.imshow(panel)
            ax.set_xticks([])
            ax.set_yticks([])
        hist = datos["hist"]
        a[2].plot(hist, color=C["acento_h"], linewidth=1.4)
        a[2].fill_between(range(256), hist, color=C["acento"], alpha=0.45)
        for u in datos["umbrales"]:
            a[2].axvline(u, color=C["parcial"], linewidth=1, linestyle="--")
        a[2].tick_params(colors=C["tenue"], labelsize=8)
        a[2].set_xlim(0, 255)
        a[4].legend(
            handles=[Patch(color=tuple(v / 255 for v in rgb), label=texto) for _, rgb, texto in ZONAS_LUZ],
            loc="upper center", bbox_to_anchor=(0.5, -0.02), ncol=2, fontsize=7,
            frameon=False, labelcolor=C["texto"], handlelength=1.2,
        )
        self.fig1.tight_layout(pad=1.5)
        self.cv1.draw()

        vector = res["vector"]
        self.ax2.clear()
        self._estilo_ax(self.ax2, f"Mapa de riesgo · {vector['imagen']}")
        self.ax2.imshow(datos["resultado_rgb"])
        self.ax2.set_xticks([])
        self.ax2.set_yticks([])
        cmap = matplotlib.colormaps["inferno"]
        leyenda = [
            Patch(color=cmap(1.0), label="Oscuro (riesgo alto)"),
            Patch(color=cmap(0.55), label="Tenue (riesgo medio)"),
            Patch(facecolor="none", edgecolor="white", label="Límite zona transitable"),
            Patch(facecolor="none", edgecolor="cyan", label="Luminaria candidata"),
        ]
        self.ax2.legend(handles=leyenda, loc="lower right", fontsize=8, framealpha=0.9,
                        facecolor=C["panel2"], edgecolor=C["borde"], labelcolor=C["texto"])
        self.fig2.tight_layout(pad=1.5)
        self.cv2.draw()

        self.tabla.delete(*self.tabla.get_children())
        for k, v in vector.items():
            self.tabla.insert("", "end", text=ETIQUETAS.get(k, k), values=(v,))

    def _dibujar_roi(self):
        ax = self.ax_roi
        item = self._item_actual()
        if item is None or item["vista"] is None:
            self._mensaje(ax, "Zona transitable (ROI)", "Selecciona una imagen")
        else:
            ax.clear()
            self._estilo_ax(ax, f"ROI · {item['nombre']}")
            ax.imshow(_a_rgb(item["vista"]))
            ax.set_xticks([])
            ax.set_yticks([])
            if item["roi"] is not None:
                poli = np.vstack([item["roi"], item["roi"][:1]])
                ax.fill(poli[:, 0], poli[:, 1], color="#FF00FF", alpha=0.18)
                ax.plot(poli[:, 0], poli[:, 1], color="#FF00FF", linewidth=2)
            if self.roi_puntos:
                pts = np.array(self.roi_puntos)
                ax.plot(pts[:, 0], pts[:, 1], "o-", color="#FFC857", linewidth=2, markersize=5)
        self.fig_roi.tight_layout(pad=1.0)
        self.cv_roi.draw()

    def _actualizar_estado(self, item):
        res = item["res"] if item else None
        if item is None:
            self.lbl_estado.config(text="Sin imagen", fg=C["claro"])
            self.lbl_info.config(text="Agrega imágenes nocturnas para comenzar.")
            return
        h, w = item["img"].shape[:2]
        roi = "con ROI" if item["roi"] is not None else "zona automática"
        if res is None:
            self.lbl_estado.config(text="Sin diagnosticar", fg=C["claro"])
            self.lbl_info.config(text=f"{item['nombre']}\n{w} × {h} px · {roi}\nPresiona «Diagnosticar».")
            return
        vector = res["vector"]
        texto, color = ESTADOS.get(vector["estado_alumbrado"], (vector["estado_alumbrado"], "claro"))
        self.lbl_estado.config(text=texto, fg=C[color])
        avisos = res["advertencias"]
        self.lbl_info.config(
            text=f"{item['nombre']} · {w} × {h} px · {roi}\n"
                 f"{vector['candidatos_luminaria']} luminarias candidatas\n"
                 f"{vector['porcentaje_zona_transitable']} % de la imagen es transitable\n"
                 f"{vector['porcentaje_area_oscura_transitable']} % de lo transitable está oscuro\n"
                 f"Índice de riesgo: {vector['nivel_riesgo']} · {res['segundos']:.2f} s"
                 + (f"\nAvisos: {', '.join(avisos)}" if avisos else ""))

    def _refrescar_lista(self):
        seleccion = self.actual
        self.lista.delete(0, "end")
        self.resumen.delete(*self.resumen.get_children())
        for indice, item in enumerate(self.items):
            estado = item["res"]["vector"]["estado_alumbrado"] if item["res"] else None
            self.lista.insert("end", f" {item['nombre']}  ·  {ICONOS.get(estado, 'pendiente')}")
            color = ESTADOS[estado][1] if estado in ESTADOS else "tenue"
            self.lista.itemconfig("end", fg=C[color])
            if item["res"]:
                v = item["res"]["vector"]
                valores = (ESTADOS.get(estado, (estado,))[0], v["porcentaje_zona_transitable"],
                           v["porcentaje_area_oscura_transitable"], v["nivel_riesgo"],
                           v["candidatos_luminaria"], "sí" if item["roi"] is not None else "—",
                           f"{item['res']['segundos']:.2f}")
            else:
                valores = ("pendiente", "", "", "", "", "sí" if item["roi"] is not None else "—", "")
            self.resumen.insert("", "end", iid=str(indice), text=item["nombre"],
                                values=valores, tags=(estado or "",))
        if seleccion is not None and seleccion < len(self.items):
            self.lista.selection_set(seleccion)
            self.lista.see(seleccion)

    def _mostrar_actual(self):
        item = self._item_actual()
        self.roi_puntos = []
        self._actualizar_estado(item)
        if item is not None and item["res"] is not None:
            self._dibujar_resultados(item["res"])
        else:
            self.tabla.delete(*self.tabla.get_children())
            for ax, t in zip(self.axes, TITULOS_PANELES):
                self._mensaje(ax, t, "sin diagnóstico")
            if item is not None:
                ax = self.axes[0]
                ax.clear()
                self._estilo_ax(ax, TITULOS_PANELES[0])
                ax.imshow(_a_rgb(item["vista"]))
                ax.set_xticks([])
                ax.set_yticks([])
            self.fig1.tight_layout(pad=1.5)
            self.cv1.draw()
            self._mensaje(self.ax2, "Mapa de riesgo", "Presiona «Diagnosticar»")
            self.cv2.draw()
        self._dibujar_roi()

    # ================= imagenes =================
    def _item_actual(self):
        if self.actual is None or self.actual >= len(self.items):
            return None
        return self.items[self.actual]

    def _agregar_rutas(self, rutas):
        existentes = {os.path.abspath(i["ruta"]) for i in self.items}
        fallidas, nuevas = [], 0
        expandidas = []
        for ruta in rutas:
            expandidas.extend(listar_imagenes(ruta) if os.path.isdir(ruta) else [ruta])
        for ruta in expandidas:
            if os.path.abspath(ruta) in existentes:
                continue
            img = leer_imagen(ruta)
            vista = preparar_imagen(img, PipelineConfig())[0] if img is not None else None
            if vista is None:
                fallidas.append(os.path.basename(ruta))
                continue
            self.items.append({"ruta": ruta, "nombre": os.path.basename(ruta), "img": img,
                               "vista": vista, "roi": None, "res": None})
            existentes.add(os.path.abspath(ruta))
            nuevas += 1
        if nuevas and self.actual is None:
            self.actual = 0
        self._refrescar_lista()
        self._mostrar_actual()
        if fallidas:
            messagebox.showwarning("Imágenes no leídas",
                                   "No se pudieron leer:\n" + "\n".join(fallidas[:15]))

    def agregar_imagenes(self):
        patrones = " ".join(EXTENSIONES)
        rutas = filedialog.askopenfilenames(
            title="Selecciona imágenes nocturnas de alumbrado",
            filetypes=[("Imágenes", patrones), ("Todos", "*.*")])
        if rutas:
            self._agregar_rutas(list(rutas))

    def agregar_carpeta(self):
        carpeta = filedialog.askdirectory(title="Selecciona una carpeta con imágenes")
        if not carpeta:
            return
        if not listar_imagenes(carpeta):
            messagebox.showinfo("Sin imágenes", "La carpeta no contiene imágenes jpg/png/bmp.")
            return
        self._agregar_rutas([carpeta])

    def quitar_imagen(self):
        if self.en_proceso or self._item_actual() is None:
            return
        del self.items[self.actual]
        self.actual = min(self.actual, len(self.items) - 1) if self.items else None
        self._refrescar_lista()
        self._mostrar_actual()

    def limpiar_lista(self):
        if self.en_proceso or not self.items:
            return
        if messagebox.askyesno("Limpiar lista", "¿Quitar todas las imágenes de la lista?"):
            self.items, self.actual = [], None
            self._refrescar_lista()
            self._mostrar_actual()

    def _al_seleccionar(self):
        seleccion = self.lista.curselection()
        if seleccion and seleccion[0] != self.actual:
            self.actual = seleccion[0]
            self._mostrar_actual()

    def _abrir_desde_resumen(self):
        seleccion = self.resumen.selection()
        if seleccion:
            self.actual = int(seleccion[0])
            self._refrescar_lista()
            self._mostrar_actual()
            self.nb.select(self.tab_etapas)

    # ================= ROI =================
    def _clic_roi(self, evento):
        item = self._item_actual()
        if item is None or evento.inaxes != self.ax_roi or evento.xdata is None:
            return
        if evento.button == 3 or getattr(evento, "dblclick", False):
            self.cerrar_roi()
            return
        alto, ancho = item["vista"].shape[:2]
        self.roi_puntos.append((float(np.clip(evento.xdata, 0, ancho - 1)),
                                float(np.clip(evento.ydata, 0, alto - 1))))
        self._dibujar_roi()

    def deshacer_vertice(self):
        if self.roi_puntos:
            self.roi_puntos.pop()
            self._dibujar_roi()

    def cerrar_roi(self):
        item = self._item_actual()
        if item is None:
            return
        if len(self.roi_puntos) < 3:
            messagebox.showinfo("ROI", "Marca al menos 3 vértices sobre la calle.")
            return
        item["roi"] = np.round(np.array(self.roi_puntos)).astype(np.int32)
        item["res"] = None  # el diagnostico anterior ya no corresponde
        self.roi_puntos = []
        self._refrescar_lista()
        self._mostrar_actual()
        self.lbl_estado.config(text="ROI definida · vuelve a diagnosticar", fg=C["claro"])

    def limpiar_roi(self):
        item = self._item_actual()
        if item is None:
            return
        self.roi_puntos = []
        if item["roi"] is not None:
            item["roi"] = None
            item["res"] = None
            self._refrescar_lista()
        self._mostrar_actual()

    # ================= diagnostico =================
    def _config_desde_controles(self) -> PipelineConfig:
        return replace(
            PipelineConfig(),
            area_min_px_ref=int(self.area_var.get()),
            apertura=int(self.apertura_var.get()),
            sigma_base=float(self.sigma_var.get()),
            cobertura_oscura_parcial_pct=float(self.cobertura_var.get()),
            distancia_max_luminaria_px=float(self.distancia_var.get()),
        )

    def restaurar_parametros(self):
        base = PipelineConfig()
        self.area_var.set(base.area_min_px_ref)
        self.apertura_var.set(base.apertura)
        self.sigma_var.set(base.sigma_base)
        self.cobertura_var.set(base.cobertura_oscura_parcial_pct)
        self.distancia_var.set(base.distancia_max_luminaria_px)
        for variable, etiqueta, formato in self._sliders:
            etiqueta.config(text=formato.format(float(variable.get())))

    def _diagnosticar(self, item, cfg):
        r = procesar_imagen(item["img"], item["nombre"], cfg, roi=item["roi"])
        if r.bgr_original.size == 0:
            raise ValueError("Imagen no válida: " + ", ".join(r.advertencias))
        item["res"] = {
            "vector": construir_vector(r, cfg),
            "paneles": preparar_paneles(r),
            "segundos": r.tiempos.get("total", 0.0),
            "advertencias": list(r.advertencias),
        }

    def diagnosticar_actual(self):
        item = self._item_actual()
        if item is None:
            messagebox.showinfo("Aviso", "Primero agrega y selecciona una imagen.")
            return
        if self.en_proceso:
            return
        self.config(cursor="watch")
        self.lbl_estado.config(text="Diagnosticando…", fg=C["claro"])
        self.update_idletasks()
        try:
            self._diagnosticar(item, self._config_desde_controles())
        except Exception as e:
            item["res"] = None
            messagebox.showerror("Error al diagnosticar", f"{item['nombre']}: {e}")
        finally:
            self.config(cursor="")
        self._refrescar_lista()
        self._mostrar_actual()

    def diagnosticar_todas(self):
        if not self.items:
            messagebox.showinfo("Aviso", "Primero agrega imágenes.")
            return
        if self.en_proceso:
            return
        self.en_proceso = True
        cfg = self._config_desde_controles()
        self.progreso.configure(maximum=len(self.items), value=0)
        self.progreso.pack(fill="x", padx=14, pady=6)
        errores = []

        def paso(indice):
            if indice >= len(self.items):
                self.en_proceso = False
                self.progreso.pack_forget()
                self._refrescar_lista()
                self._mostrar_actual()
                self.nb.select(0)
                if errores:
                    messagebox.showwarning("Diagnóstico con errores", "\n".join(errores[:15]))
                return
            item = self.items[indice]
            self.lbl_estado.config(text=f"Diagnosticando {indice + 1}/{len(self.items)}…", fg=C["claro"])
            try:
                self._diagnosticar(item, cfg)
            except Exception as e:
                item["res"] = None
                errores.append(f"{item['nombre']}: {e}")
            self.progreso.configure(value=indice + 1)
            self._refrescar_lista()
            self.after(10, lambda: paso(indice + 1))

        paso(0)

    # ================= exportar =================
    def _diagnosticadas(self):
        return [i for i in self.items if i["res"] is not None]

    def exportar_csv(self):
        hechas = self._diagnosticadas()
        if not hechas:
            messagebox.showinfo("Aviso", "Diagnostica al menos una imagen antes de exportar.")
            return
        destino = filedialog.asksaveasfilename(
            title="Agregar resultados a un CSV",
            defaultextension=".csv", initialfile="caracteristicas_equipo5.csv",
            confirmoverwrite=False, filetypes=[("CSV", "*.csv")])
        if not destino:
            return
        if not encabezado_compatible(destino):
            messagebox.showwarning(
                "CSV incompatible",
                "Ese CSV tiene otras columnas (¿versión anterior?). Elige un archivo nuevo.")
            return
        try:
            agregar_filas_csv(destino, [i["res"]["vector"] for i in hechas])
        except (OSError, ValueError) as e:
            messagebox.showerror("Error al exportar", str(e))
            return
        messagebox.showinfo("Listo", f"{len(hechas)} fila(s) agregadas a\n{destino}")

    def guardar_resultados(self):
        hechas = self._diagnosticadas()
        if not hechas:
            messagebox.showinfo("Aviso", "Diagnostica al menos una imagen antes de guardar.")
            return
        carpeta = filedialog.askdirectory(title="Carpeta donde guardar los mapas de riesgo")
        if not carpeta:
            return
        guardadas = 0
        for item in hechas:
            nombre = os.path.splitext(item["nombre"])[0] + SUFIJO_RESULTADO + ".png"
            guardadas += guardar_imagen(os.path.join(carpeta, nombre),
                                        item["res"]["paneles"]["resultado_bgr"])
        messagebox.showinfo("Listo", f"{guardadas} mapa(s) de riesgo guardados en\n{carpeta}")


def ejecutar(rutas_iniciales=None):
    App(rutas_iniciales).mainloop()
