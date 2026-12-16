"""Ejecución local y acotada del backup configurado para HERMES."""

from __future__ import annotations

import csv
import json
import os
import subprocess
import tempfile
import threading
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any


DIRECTORIO_BACKUP = Path(r"C:\SystemScript")
RUTA_USE_BAT = DIRECTORIO_BACKUP / "use.bat"
RUTA_MARCADOR_BACKUP = DIRECTORIO_BACKUP / "last_run_date.txt"
NOMBRE_VERSION_BACKUP = "VersionA.exe"

_LOCK_BACKUP = threading.Lock()
_PROCESO_BACKUP: subprocess.Popen | None = None


class BackupYaEnEjecucionError(RuntimeError):
    """Indica que ya existe una ejecución local del backup."""


def _existe_use_bat() -> bool:
    return RUTA_USE_BAT.is_file()


def _ruta_estado_local() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        raiz = Path(local_app_data)
    else:
        raiz = Path.home() / "AppData" / "Local"
    return raiz / "Hermes" / "backup_state.json"


def _timestamp_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace(
        "+00:00",
        "Z",
    )


def _guardar_estado_local(estado: dict[str, Any]) -> None:
    ruta = _ruta_estado_local()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=ruta.parent,
            prefix="backup_state_",
            suffix=".tmp",
            delete=False,
        ) as archivo:
            temporal = archivo.name
            json.dump(estado, archivo, ensure_ascii=False, separators=(",", ":"))
            archivo.flush()
            os.fsync(archivo.fileno())
        os.replace(temporal, ruta)
    finally:
        if temporal is not None and os.path.exists(temporal):
            os.remove(temporal)


def registrar_orden_recibida(order_id: int) -> None:
    with _LOCK_BACKUP:
        _guardar_estado_local(
            {
                "order_id": order_id,
                "estado_ejecucion": "orden_recibida",
                "orden_recibida_en": _timestamp_utc(),
                "proceso_iniciado_en": None,
                "proceso_terminado_en": None,
                "pid": None,
                "codigo_salida": None,
                "detalle": None,
            }
        )


def registrar_fallo_inicio(order_id: int, detalle: str) -> None:
    with _LOCK_BACKUP:
        _guardar_estado_local(
            {
                "order_id": order_id,
                "estado_ejecucion": "fallido",
                "orden_recibida_en": _timestamp_utc(),
                "proceso_iniciado_en": None,
                "proceso_terminado_en": _timestamp_utc(),
                "pid": None,
                "codigo_salida": None,
                "detalle": detalle[:1000],
            }
        )


def _leer_marcador() -> dict[str, str | None]:
    try:
        valor = RUTA_MARCADOR_BACKUP.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return {"fecha": None, "estado": "pendiente"}
    except (OSError, UnicodeError) as exc:
        return {
            "fecha": None,
            "estado": "desconocido",
            "detalle": str(exc)[:1000],
        }

    try:
        fecha_marcador = date.fromisoformat(valor)
    except ValueError:
        return {
            "fecha": None,
            "estado": "desconocido",
            "detalle": "last_run_date.txt no contiene una fecha YYYY-MM-DD válida",
        }
    if fecha_marcador.isoformat() != valor:
        return {
            "fecha": None,
            "estado": "desconocido",
            "detalle": "last_run_date.txt no contiene una fecha YYYY-MM-DD válida",
        }

    hoy = date.today()
    if fecha_marcador > hoy:
        return {
            "fecha": fecha_marcador.isoformat(),
            "estado": "desconocido",
            "detalle": "La fecha del marcador está en el futuro",
        }
    vigente = (
        fecha_marcador.year == hoy.year
        and fecha_marcador.month == hoy.month
        and fecha_marcador.day >= 15
    )
    return {
        "fecha": fecha_marcador.isoformat(),
        "estado": "registrado" if vigente else "pendiente",
    }


def finalizar_backup(proceso: subprocess.Popen, order_id: int) -> dict[str, Any]:
    codigo_salida = proceso.wait()
    terminado_en = _timestamp_utc()
    marcador = _leer_marcador()
    with _LOCK_BACKUP:
        try:
            estado_actual = _leer_estado_archivo()
        except (OSError, RuntimeError) as exc:
            print(f"[BACKUP][ERROR] No se pudo leer el estado final: {exc}")
            estado_actual = {}
        coincide = estado_actual.get("order_id") == order_id
        resultado = {
            "order_id": order_id,
            "estado_ejecucion": "completado" if codigo_salida == 0 else "fallido",
            "orden_recibida_en": estado_actual.get("orden_recibida_en")
            if coincide
            else None,
            "proceso_iniciado_en": estado_actual.get("proceso_iniciado_en")
            if coincide
            else None,
            "proceso_terminado_en": terminado_en,
            "codigo_salida": codigo_salida,
            "pid": estado_actual.get("pid") if coincide else proceso.pid,
            "detalle": None
            if codigo_salida == 0
            else f"use.bat terminó con código de salida {codigo_salida}",
            "marcador": marcador,
        }
        if coincide:
            try:
                estado_actual.update(resultado)
                _guardar_estado_local(estado_actual)
            except (OSError, RuntimeError) as exc:
                print(f"[BACKUP][ERROR] No se pudo persistir el resultado: {exc}")
    return resultado


def registrar_resultado_desconocido(order_id: int, detalle: str) -> dict[str, Any]:
    resultado = {
        "order_id": order_id,
        "estado_ejecucion": "desconocido",
        "orden_recibida_en": None,
        "proceso_iniciado_en": None,
        "proceso_terminado_en": None,
        "codigo_salida": None,
        "pid": None,
        "detalle": detalle[:1000],
        "marcador": _leer_marcador(),
    }
    with _LOCK_BACKUP:
        try:
            estado_actual = _leer_estado_archivo()
            if estado_actual.get("order_id") == order_id:
                resultado["orden_recibida_en"] = estado_actual.get(
                    "orden_recibida_en"
                )
                resultado["proceso_iniciado_en"] = estado_actual.get(
                    "proceso_iniciado_en"
                )
                resultado["pid"] = estado_actual.get("pid")
                estado_actual.update(resultado)
                _guardar_estado_local(estado_actual)
        except (OSError, RuntimeError) as exc:
            print(f"[BACKUP][ERROR] No se pudo persistir el resultado: {exc}")
    return resultado


def _leer_estado_archivo() -> dict[str, Any]:
    try:
        with _ruta_estado_local().open("r", encoding="utf-8") as archivo:
            estado = json.load(archivo)
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"No se pudo leer el estado local de backup: {exc}") from exc
    if not isinstance(estado, dict):
        raise RuntimeError("El estado local de backup tiene un formato inválido")
    return estado


def obtener_estado_backup() -> dict[str, Any]:
    marcador = _leer_marcador()
    try:
        with _LOCK_BACKUP:
            estado = _leer_estado_archivo()
            activo = (
                _PROCESO_BACKUP is not None
                and _PROCESO_BACKUP.poll() is None
            ) or _versiona_esta_activo()
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        return {
            "estado_ejecucion": "desconocido",
            "detalle": str(exc)[:1000],
            "marcador": marcador,
            "consultado_en": _timestamp_utc(),
        }

    estado_ejecucion = estado.get("estado_ejecucion", "desconocido")
    if estado_ejecucion in {"orden_recibida", "iniciado"}:
        if activo:
            estado_ejecucion = "iniciado"
        else:
            estado_ejecucion = "desconocido"
            estado["detalle"] = (
                "El cliente se reinició o perdió el proceso antes de registrar "
                "su resultado"
            )
    return {
        **estado,
        "estado_ejecucion": estado_ejecucion,
        "marcador": marcador,
        "consultado_en": _timestamp_utc(),
    }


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


def iniciar_backup(order_id: int) -> subprocess.Popen:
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
        estado = _leer_estado_archivo()

        comspec = os.environ.get("COMSPEC", r"C:\Windows\System32\cmd.exe")
        proceso = subprocess.Popen(
            [comspec, "/d", "/c", str(RUTA_USE_BAT)],
            cwd=str(DIRECTORIO_BACKUP),
            shell=False,
        )
        _PROCESO_BACKUP = proceso
        estado.update(
            {
                "order_id": order_id,
                "estado_ejecucion": "iniciado",
                "proceso_iniciado_en": _timestamp_utc(),
                "pid": proceso.pid,
                "codigo_salida": None,
                "detalle": None,
            }
        )
        try:
            _guardar_estado_local(estado)
        except OSError as exc:
            print(f"[BACKUP][ERROR] No se pudo persistir el inicio: {exc}")
        return proceso
