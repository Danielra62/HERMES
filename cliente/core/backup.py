"""Ejecución local y acotada del backup configurado para HERMES."""

from __future__ import annotations

import csv
import os
import subprocess
import threading
from pathlib import Path


DIRECTORIO_BACKUP = Path(r"C:\SystemScript")
RUTA_USE_BAT = DIRECTORIO_BACKUP / "use.bat"
NOMBRE_VERSION_BACKUP = "VersionA.exe"

_LOCK_BACKUP = threading.Lock()
_PROCESO_BACKUP: subprocess.Popen | None = None


class BackupYaEnEjecucionError(RuntimeError):
    """Indica que ya existe una ejecución local del backup."""


def _existe_use_bat() -> bool:
    return RUTA_USE_BAT.is_file()


def _versiona_esta_activo() -> bool:
    resultado = subprocess.run(
        [
            "tasklist",
            "/FI",
            f"IMAGENAME eq {NOMBRE_VERSION_BACKUP}",
            "/FO",
            "CSV",
            "/NH",
        ],
        check=True,
        capture_output=True,
        text=True,
        encoding="mbcs",
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return any(
        fila and fila[0].casefold() == NOMBRE_VERSION_BACKUP.casefold()
        for fila in csv.reader(resultado.stdout.splitlines())
    )


def backup_en_ejecucion() -> bool:
    with _LOCK_BACKUP:
        if _PROCESO_BACKUP is not None and _PROCESO_BACKUP.poll() is None:
            return True
        return _versiona_esta_activo()


def iniciar_backup() -> int:
    """Inicia únicamente el batch configurado, con C:\\SystemScript como cwd."""
    global _PROCESO_BACKUP

    with _LOCK_BACKUP:
        if _PROCESO_BACKUP is not None and _PROCESO_BACKUP.poll() is None:
            raise BackupYaEnEjecucionError("El backup ya está ejecutándose")
        if _versiona_esta_activo():
            raise BackupYaEnEjecucionError(
                "VersionA.exe ya está ejecutándose en este equipo"
            )
        if not _existe_use_bat():
            raise FileNotFoundError(f"No existe el script configurado: {RUTA_USE_BAT}")

        comspec = os.environ.get("COMSPEC", r"C:\Windows\System32\cmd.exe")
        proceso = subprocess.Popen(
            [comspec, "/d", "/c", str(RUTA_USE_BAT)],
            cwd=str(DIRECTORIO_BACKUP),
            shell=False,
        )
        _PROCESO_BACKUP = proceso
        return proceso.pid
