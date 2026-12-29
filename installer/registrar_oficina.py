"""Registra una PC de oficina en el JSON compartido de HERMES."""

from __future__ import annotations

import ipaddress
import json
import os
import subprocess
import sys
import tempfile
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk

from installer.registrar_inventario import (
    _conectar_smb,
    _desconectar_smb,
    actualizar_inventario,
    listar_ipv4_locales,
)


RUTA_REPOSITORIO = Path(r"C:\Repositorio")
RUTA_COMPARTIDA = Path(r"\\172.16.20.196\compartirV\pa Hermes")
RECURSO_SMB = r"\\172.16.20.196\compartirV"
NOMBRE_JSON = "registro_oficinas_hermes.json"


def _normalizar_nombre(valor: str) -> str:
    return " ".join(valor.replace("_", " ").split())


def separar_oficina_usuario(nombre_carpeta: str) -> tuple[str, str]:
    """Convierte NOMBRE_OFICINA-NOMBRE_USUARIO a campos visibles."""
    oficina_cruda, separador, usuario_crudo = nombre_carpeta.partition("-")
    oficina = _normalizar_nombre(oficina_cruda)
    usuario = _normalizar_nombre(usuario_crudo)
    if not separador or not oficina or not usuario:
        raise ValueError(
            "La carpeta debe seguir el formato NOMBRE_OFICINA-NOMBRE_USUARIO."
        )
    return oficina, usuario


def leer_datos_repositorio(
    ruta_repositorio: str | os.PathLike[str] = RUTA_REPOSITORIO,
) -> tuple[str, str] | None:
    """Obtiene oficina/usuario si Repositorio contiene una única carpeta válida."""
    ruta = Path(ruta_repositorio)
    if not ruta.exists():
        return None
    if not ruta.is_dir():
        raise ValueError(f"{ruta} existe, pero no es una carpeta.")

    carpetas = sorted(
        (
            elemento
            for elemento in ruta.iterdir()
            if elemento.is_dir() and elemento.name.casefold() not in {"log", "logs"}
        ),
        key=lambda elemento: elemento.name.casefold(),
    )
    if len(carpetas) != 1:
        raise ValueError(
            "No se encontró exactamente una carpeta de oficina aparte de Log."
        )
    return separar_oficina_usuario(carpetas[0].name)


def _ruta_pendiente(
    registro: dict[str, str],
    directorio_salida: str | os.PathLike[str] | None = None,
) -> Path:
    if directorio_salida is None:
        candidatos = (
            Path.home() / "Desktop",
            Path.home() / "Documents",
            Path.home(),
        )
        salida = next((ruta for ruta in candidatos if ruta.is_dir()), None)
        if salida is None:
            raise OSError("No se encontró una carpeta local para guardar el JSON.")
    else:
        salida = Path(directorio_salida)
        if not salida.is_dir():
            raise OSError(f"La carpeta de salida no existe: {salida}")

    marca_tiempo = datetime.now().strftime("%Y%m%d-%H%M%S")
    ip_archivo = registro["ip"].replace(":", "_")
    return salida / f"registro_oficinas_pendiente_{ip_archivo}_{marca_tiempo}.json"


def guardar_registro_pendiente(
    nombre: str,
    ip: str,
    grupo: str,
    directorio_salida: str | os.PathLike[str] | None = None,
) -> Path:
    """Guarda un JSON local compatible para enviar manualmente más tarde."""
    ruta = _ruta_pendiente(
        {"nombre": nombre, "ip": ip, "grupo": grupo},
        directorio_salida,
    )
    datos = {"instalaciones": [{"nombre": nombre, "ip": ip, "grupo": grupo}]}
    temporal: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=ruta.parent,
            prefix=f".{ruta.name}.",
            suffix=".tmp",
            delete=False,
        ) as archivo:
            temporal = archivo.name
            json.dump(datos, archivo, ensure_ascii=False, indent=2)
            archivo.write("\n")
            archivo.flush()
            os.fsync(archivo.fileno())
        os.replace(temporal, ruta)
    finally:
        if temporal is not None and os.path.exists(temporal):
            os.remove(temporal)
    return ruta


def _validar_ip(ip: str) -> None:
    direccion = ipaddress.ip_address(ip)
    if (
        direccion.version != 4
        or direccion.is_loopback
        or direccion.is_link_local
        or direccion.is_unspecified
    ):
        raise ValueError("Selecciona una dirección IPv4 válida de la red.")


class RegistroOficina:
    def __init__(self, raiz: tk.Tk) -> None:
        self.raiz = raiz
        raiz.title("Registro del cliente HERMES - Oficina")
        raiz.resizable(False, False)

        marco = ttk.Frame(raiz, padding=16)
        marco.grid(sticky="nsew")
        marco.columnconfigure(1, weight=1)

        oficina_inicial = ""
        usuario_inicial = ""
        try:
            datos = leer_datos_repositorio()
            if datos is not None:
                oficina_inicial, usuario_inicial = datos
        except (OSError, ValueError) as exc:
            messagebox.showwarning(
                "No se pudieron detectar los datos de oficina",
                f"Completa los datos manualmente.\n\n{exc}",
                parent=raiz,
            )

        ttk.Label(marco, text="Oficina / grupo:").grid(
            row=0, column=0, sticky="w", padx=(0, 10), pady=5
        )
        self.oficina = ttk.Entry(marco, width=36)
        self.oficina.insert(0, oficina_inicial)
        self.oficina.grid(row=0, column=1, sticky="ew", pady=5)

        ttk.Label(marco, text="Usuario / nombre en HERMES:").grid(
            row=1, column=0, sticky="w", padx=(0, 10), pady=5
        )
        self.usuario_nombre = ttk.Entry(marco, width=36)
        self.usuario_nombre.insert(0, usuario_inicial)
        self.usuario_nombre.grid(row=1, column=1, sticky="ew", pady=5)

        ttk.Label(marco, text="Dirección IPv4:").grid(
            row=2, column=0, sticky="w", padx=(0, 10), pady=5
        )
        self.ip = ttk.Combobox(marco, width=33, state="normal")
        self.ip.grid(row=2, column=1, sticky="ew", pady=5)
        try:
            ips = listar_ipv4_locales()
        except OSError as exc:
            ips = []
            messagebox.showwarning(
                "No se pudieron detectar las IP",
                f"Elige o escribe manualmente la IPv4 correcta.\n\n{exc}",
                parent=raiz,
            )
        self.ip["values"] = ips
        if ips:
            self.ip.current(0)

        ttk.Separator(marco).grid(
            row=3, column=0, columnspan=2, sticky="ew", pady=10
        )
        ttk.Label(marco, text="Credenciales de la carpeta compartida").grid(
            row=4, column=0, columnspan=2, sticky="w", pady=5
        )
        ttk.Label(marco, text="Usuario:").grid(
            row=5, column=0, sticky="w", padx=(0, 10), pady=5
        )
        self.credencial_usuario = ttk.Entry(marco, width=36)
        self.credencial_usuario.grid(row=5, column=1, sticky="ew", pady=5)

        ttk.Label(marco, text="Contraseña:").grid(
            row=6, column=0, sticky="w", padx=(0, 10), pady=5
        )
        self.contrasena = ttk.Entry(marco, width=36, show="*")
        self.contrasena.grid(row=6, column=1, sticky="ew", pady=5)

        ttk.Label(
            marco,
            text=f"Se conservarán las demás entradas de {NOMBRE_JSON}.",
            wraplength=420,
        ).grid(row=7, column=0, columnspan=2, sticky="w", pady=(8, 4))

        botones = ttk.Frame(marco)
        botones.grid(row=8, column=0, columnspan=2, sticky="e", pady=(10, 0))
        ttk.Button(botones, text="Cancelar registro", command=self.cancelar).pack(
            side="right", padx=(8, 0)
        )
        ttk.Button(botones, text="Registrar", command=self.registrar).pack(
            side="right"
        )
        raiz.protocol("WM_DELETE_WINDOW", self.cancelar)

    def cancelar(self) -> None:
        self.raiz.destroy()
        raise SystemExit(1)

    def _guardar_local_y_abrir(self, nombre: str, ip: str, oficina: str) -> None:
        try:
            ruta = guardar_registro_pendiente(nombre, ip, oficina)
        except OSError as exc:
            messagebox.showerror(
                "No se pudo guardar el registro local",
                f"{exc}\n\nLa aplicación quedó instalada, pero no se creó el JSON.",
                parent=self.raiz,
            )
            return

        try:
            subprocess.Popen(["notepad.exe", str(ruta)])
        except OSError as exc:
            messagebox.showwarning(
                "JSON guardado",
                f"El archivo se guardó, pero no se pudo abrir en el Bloc de notas:\n"
                f"{ruta}\n\n{exc}",
                parent=self.raiz,
            )
        else:
            messagebox.showinfo(
                "Registro pendiente",
                "HERMES quedó instalado, pero no se registró en la carpeta "
                "compartida. El JSON con los datos quedó abierto para que puedas "
                f"guardarlo o enviarlo:\n\n{ruta}",
                parent=self.raiz,
            )
        self.raiz.destroy()
        raise SystemExit(2)

    def registrar(self) -> None:
        oficina = self.oficina.get().strip()
        nombre = self.usuario_nombre.get().strip()
        ip = self.ip.get().strip()
        usuario = self.credencial_usuario.get().strip()
        contrasena = self.contrasena.get()
        if not all((oficina, nombre, ip, usuario, contrasena)):
            messagebox.showerror(
                "Faltan datos",
                "Completa oficina, nombre, IPv4 y credenciales del recurso compartido.",
                parent=self.raiz,
            )
            return
        try:
            _validar_ip(ip)
        except ValueError as exc:
            messagebox.showerror("IPv4 no válida", str(exc), parent=self.raiz)
            return

        ruta_json = RUTA_COMPARTIDA / NOMBRE_JSON
        while True:
            conectado = False
            error: OSError | ValueError | json.JSONDecodeError | None = None
            try:
                _conectar_smb(usuario, contrasena)
                conectado = True
                actualizar_inventario(ruta_json, nombre, ip, grupo=oficina)
            except (OSError, ValueError, json.JSONDecodeError) as exc:
                error = exc
            finally:
                if conectado:
                    try:
                        _desconectar_smb()
                    except OSError as exc:
                        messagebox.showwarning(
                            "Aviso de conexión",
                            "El registro se actualizó, pero Windows no cerró la "
                            f"conexión SMB temporal:\n{exc}",
                            parent=self.raiz,
                        )

            if error is None:
                self.contrasena.delete(0, tk.END)
                messagebox.showinfo(
                    "Registro completado",
                    f"{nombre} ({ip}) quedó registrado en el grupo {oficina}.",
                    parent=self.raiz,
                )
                self.raiz.destroy()
                return

            reintentar = messagebox.askretrycancel(
                "No se pudo actualizar el registro",
                f"{error}\n\nLa instalación de HERMES se conservará. "
                "Pulsa Reintentar para volver a intentar la escritura o Cancelar "
                "para guardar el JSON localmente y abrirlo.",
                parent=self.raiz,
            )
            if reintentar:
                continue
            self._guardar_local_y_abrir(nombre, ip, oficina)
            return


def main() -> None:
    if sys.platform != "win32":
        raise SystemExit("El registro de oficinas está disponible únicamente en Windows.")
    raiz = tk.Tk()
    RegistroOficina(raiz)
    raiz.mainloop()


if __name__ == "__main__":
    main()
