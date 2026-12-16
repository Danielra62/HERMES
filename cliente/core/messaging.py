"""Ventanas de mensajes para la interfaz Tk del cliente."""

import tkinter as tk
from tkinter import ttk

from shared.constants import ICONOS


_ICONOS_TEXTO = {
    ICONOS["info"]: "i",
    ICONOS["pregunta"]: "?",
    ICONOS["alerta"]: "!",
    ICONOS["error"]: "x",
}


def mostrar_mensaje(
    raiz: tk.Tk,
    titulo: str,
    texto: str,
    icono: str,
) -> tk.Toplevel:
    """Crea un diálogo de mensaje como ventana hija de la interfaz del cliente."""
    ventana = tk.Toplevel(raiz)
    ventana.title(titulo)
    ventana.resizable(False, False)

    marco = ttk.Frame(ventana, padding=18)
    marco.grid(row=0, column=0, sticky="nsew")
    marco.columnconfigure(1, weight=1)

    simbolo = _ICONOS_TEXTO.get(ICONOS.get(icono, ICONOS["info"]), "i")
    etiqueta_icono = ttk.Label(
        marco,
        text=simbolo,
        anchor="center",
        width=3,
        font=("Segoe UI", 22, "bold"),
    )
    etiqueta_icono.grid(row=0, column=0, sticky="n", padx=(0, 14))

    etiqueta_texto = ttk.Label(
        marco,
        text=texto,
        justify="left",
        wraplength=min(520, max(280, int(ventana.winfo_screenwidth() * 0.6))),
    )
    etiqueta_texto.grid(row=0, column=1, sticky="w")

    boton = ttk.Button(marco, text="Aceptar", command=ventana.destroy)
    boton.grid(row=1, column=0, columnspan=2, sticky="e", pady=(18, 0))
    ventana.bind("<Escape>", lambda _evento: ventana.destroy())
    ventana.protocol("WM_DELETE_WINDOW", ventana.destroy)

    return ventana
