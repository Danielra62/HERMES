"""Emisión TCP y consulta del estado de las órdenes de backup."""

from __future__ import annotations

import json
import secrets
import socket
from datetime import date, datetime, timezone
from typing import Any

from admin.core import backup_state
from shared.constants import PUERTO, TIMEOUT, TIMEOUT_BACKUP_RESULTADO
from shared.protocol import TipoOrden, enviar_orden, recibir_orden, recv_exact


_ESTADOS_EJECUCION = {
    "desconocido",
    "orden_recibida",
    "iniciado",
    "completado",
    "fallido",
}
_ESTADOS_MENSUALES = {"desconocido", "pendiente", "registrado"}


def _ahora_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace(
        "+00:00",
        "Z",
    )


def _persistir(cliente_id: int, campos: dict[str, Any]) -> None:
    resultado = backup_state.actualizar_estado_backup(cliente_id, campos)
    if not resultado.get("ok"):
        raise RuntimeError(resultado.get("error", "No se pudo persistir el estado"))
    if not resultado.get("actualizado"):
        raise RuntimeError(
            f"El cliente id={cliente_id} no está habilitado para backup"
        )


def _configurar_conexion(cliente_id: int) -> str:
    configuracion = backup_state.obtener_configuracion_backup(cliente_id)
    if not configuracion.get("ok"):
        raise RuntimeError(configuracion.get("error", "Cliente no habilitado"))
    return configuracion["ip"]


def _conectar(ip: str, timeout: float) -> socket.socket:
    conn = socket.create_connection(
        (ip, PUERTO),
        timeout=min(timeout, TIMEOUT),
    )
    conn.settimeout(timeout)
    return conn


def _parsear_respuesta(
    conn: socket.socket,
    tipo_esperado: TipoOrden,
    order_id: int,
) -> dict[str, Any]:
    tipo, order_id_recibido, payload = recibir_orden(conn)
    if tipo != tipo_esperado or order_id_recibido != order_id:
        raise ValueError("La respuesta del cliente no coincide con la orden enviada")
    try:
        datos = json.loads(payload.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("El cliente envió una respuesta JSON inválida") from exc
    if not isinstance(datos, dict):
        raise ValueError("La respuesta del cliente debe ser un objeto JSON")
    return datos


def _campos_estado_remoto(
    datos: dict[str, Any],
    order_id: int | None,
    *,
    consultado_en: str,
) -> dict[str, Any]:
    order_id_remoto = datos.get("order_id")
    if order_id is not None and order_id_remoto not in (None, order_id):
        raise ValueError("El order_id del resultado no coincide con la orden")
    if order_id is None and order_id_remoto is not None and type(order_id_remoto) is not int:
        raise ValueError("El order_id consultado no es un entero")
    estado_ejecucion = datos.get("estado_ejecucion", "desconocido")
    if estado_ejecucion not in _ESTADOS_EJECUCION:
        raise ValueError("El cliente informó un estado de ejecución inválido")

    marcador = datos.get("marcador")
    if not isinstance(marcador, dict):
        raise ValueError("La respuesta del cliente no incluye un marcador válido")
    estado_mensual = marcador.get("estado", "desconocido")
    fecha_marcador = marcador.get("fecha")
    if estado_mensual not in _ESTADOS_MENSUALES:
        raise ValueError("El cliente informó un estado mensual inválido")
    if fecha_marcador is not None and not isinstance(fecha_marcador, str):
        raise ValueError("La fecha del marcador debe ser texto o null")
    if fecha_marcador is not None:
        try:
            fecha_normalizada = date.fromisoformat(fecha_marcador).isoformat()
        except ValueError as exc:
            raise ValueError("El cliente informó una fecha de marcador inválida") from exc
        if fecha_normalizada != fecha_marcador:
            raise ValueError("El cliente informó una fecha de marcador inválida")
    for campo in (
        "orden_recibida_en",
        "proceso_iniciado_en",
        "proceso_terminado_en",
    ):
        if datos.get(campo) is not None and not isinstance(datos[campo], str):
            raise ValueError(f"{campo} debe ser texto o null")

    codigo_salida = datos.get("codigo_salida")
    if codigo_salida is not None and type(codigo_salida) is not int:
        raise ValueError("El código de salida informado no es un entero")
    pid = datos.get("pid")
    if pid is not None and type(pid) is not int:
        raise ValueError("El PID informado no es un entero")
    detalle = datos.get("detalle", marcador.get("detalle"))
    if detalle is not None and not isinstance(detalle, str):
        raise ValueError("El detalle informado debe ser texto o null")

    return {
        "estado_ejecucion": estado_ejecucion,
        "estado_mensual": estado_mensual,
        "ultimo_order_id": order_id if order_id is not None else order_id_remoto,
        "orden_recibida_en": datos.get("orden_recibida_en"),
        "proceso_iniciado_en": datos.get("proceso_iniciado_en"),
        "proceso_terminado_en": datos.get("proceso_terminado_en"),
        "codigo_salida": codigo_salida,
        "pid": pid,
        "detalle": detalle,
        "fecha_marcador": fecha_marcador,
        "ultima_consulta_en": consultado_en,
    }


def _resultado_error(
    cliente_id: int,
    order_id: int | None,
    exc: Exception,
) -> dict[str, Any]:
    return {
        "ok": False,
        "cliente_id": cliente_id,
        "order_id": order_id,
        "error": str(exc),
    }


def enviar_orden_backup(
    cliente_id: int,
    *,
    timeout: float = TIMEOUT_BACKUP_RESULTADO,
    confirmar_desconocido: bool = False,
    operador: str = "",
) -> dict[str, Any]:
    """Inicia el backup y persiste el ACK inicial y el resultado final."""
    if type(cliente_id) is not int or cliente_id <= 0:
        raise ValueError("cliente_id debe ser un entero positivo")
    if timeout <= 0:
        raise ValueError("El timeout debe ser positivo")
    order_id = secrets.randbelow(0xFFFFFFFF) + 1
    reserva = backup_state.reservar_ejecucion_backup(
        cliente_id,
        order_id,
        confirmar_desconocido=confirmar_desconocido,
        operador=operador,
    )
    if not reserva.get("ok"):
        return {
            "ok": False,
            "cliente_id": cliente_id,
            "order_id": order_id,
            "error": reserva.get("error", "No se pudo reservar el envío"),
            "requiere_confirmacion": reserva.get("requiere_confirmacion", False),
            "activo": reserva.get("activo", False),
        }

    orden_enviada = False
    try:
        ip = _configurar_conexion(cliente_id)
        with _conectar(ip, timeout) as conn:
            orden_enviada = True
            enviar_orden(conn, TipoOrden.EJECUTAR_BACKUP, order_id, b"")
            respuesta = recv_exact(conn, 2)
            if respuesta == b"ER":
                detalle = "El cliente rechazó la orden de backup"
                _persistir(
                    cliente_id,
                    {
                        "estado_ejecucion": "fallido",
                        "proceso_terminado_en": _ahora_utc(),
                        "detalle": detalle,
                    },
                )
                return {
                    "ok": False,
                    "cliente_id": cliente_id,
                    "ip": ip,
                    "order_id": order_id,
                    "error": detalle,
                }
            if respuesta != b"RC":
                raise ValueError(f"ACK inicial inesperado: {respuesta!r}")

            _persistir(
                cliente_id,
                {
                    "estado_ejecucion": "orden_recibida",
                    "orden_recibida_en": _ahora_utc(),
                },
            )
            respuesta = recv_exact(conn, 2)
            if respuesta == b"ER":
                detalle = "El cliente no pudo iniciar el proceso de backup"
                _persistir(
                    cliente_id,
                    {
                        "estado_ejecucion": "fallido",
                        "proceso_terminado_en": _ahora_utc(),
                        "detalle": detalle,
                    },
                )
                return {
                    "ok": False,
                    "cliente_id": cliente_id,
                    "ip": ip,
                    "order_id": order_id,
                    "error": detalle,
                }
            if respuesta != b"OK":
                raise ValueError(f"ACK de inicio inesperado: {respuesta!r}")

            iniciado_en = _ahora_utc()
            _persistir(
                cliente_id,
                {
                    "estado_ejecucion": "iniciado",
                    "proceso_iniciado_en": iniciado_en,
                },
            )
            resultado = _parsear_respuesta(
                conn,
                TipoOrden.RESULTADO_BACKUP,
                order_id,
            )
            campos = _campos_estado_remoto(
                resultado,
                order_id,
                consultado_en=_ahora_utc(),
            )
            _persistir(cliente_id, campos)

        return {
            "ok": campos["estado_ejecucion"] == "completado",
            "cliente_id": cliente_id,
            "ip": ip,
            "order_id": order_id,
            "resultado": resultado,
        }
    except (OSError, ConnectionError, RuntimeError, ValueError) as exc:
        if orden_enviada:
            consulta = consultar_estado_backup(cliente_id)
            if consulta.get("ok"):
                estado_remoto = consulta["estado"]
                if estado_remoto.get("order_id") == order_id:
                    return {
                        "ok": estado_remoto.get("estado_ejecucion") == "completado",
                        "cliente_id": cliente_id,
                        "ip": consulta["ip"],
                        "order_id": order_id,
                        "resultado_recuperado": True,
                        "error": str(exc),
                        "resultado": estado_remoto,
                    }
        try:
            _persistir(
                cliente_id,
                {
                    "estado_ejecucion": "desconocido"
                    if orden_enviada
                    else "fallido",
                    "ultimo_order_id": order_id,
                    "detalle": str(exc)[:1000],
                },
            )
        except RuntimeError as persistencia_exc:
            return _resultado_error(
                cliente_id,
                order_id,
                RuntimeError(f"{exc}; además: {persistencia_exc}"),
            )
        return _resultado_error(cliente_id, order_id, exc)
    finally:
        liberacion = backup_state.liberar_reserva_backup(cliente_id, order_id)
        if not liberacion.get("ok"):
            print(
                "[BACKUP][ERROR] No se pudo liberar la reserva de "
                f"cliente {cliente_id}: {liberacion.get('error')}"
            )


def consultar_estado_backup(
    cliente_id: int,
    *,
    timeout: float = TIMEOUT,
) -> dict[str, Any]:
    """Consulta por TCP la ejecución local y el marcador del último backup."""
    if type(cliente_id) is not int or cliente_id <= 0:
        raise ValueError("cliente_id debe ser un entero positivo")
    if timeout <= 0:
        raise ValueError("El timeout debe ser positivo")
    order_id = secrets.randbelow(0xFFFFFFFF) + 1
    try:
        ip = _configurar_conexion(cliente_id)
        with _conectar(ip, timeout) as conn:
            enviar_orden(
                conn,
                TipoOrden.CONSULTAR_ESTADO_BACKUP,
                order_id,
                b"",
            )
            datos = _parsear_respuesta(
                conn,
                TipoOrden.RESPUESTA_ESTADO_BACKUP,
                order_id,
            )

        campos = _campos_estado_remoto(
            datos,
            datos.get("order_id"),
            consultado_en=_ahora_utc(),
        )
        _persistir(cliente_id, campos)
        return {
            "ok": True,
            "cliente_id": cliente_id,
            "ip": ip,
            "estado": datos,
        }
    except (OSError, ConnectionError, RuntimeError, ValueError) as exc:
        try:
            _persistir(
                cliente_id,
                {
                    "estado_ejecucion": "desconocido",
                    "estado_mensual": "desconocido",
                    "fecha_marcador": None,
                    "ultima_consulta_en": _ahora_utc(),
                    "detalle": str(exc)[:1000],
                },
            )
        except RuntimeError as persistencia_exc:
            return _resultado_error(
                cliente_id,
                order_id,
                RuntimeError(f"{exc}; además: {persistencia_exc}"),
            )
        return _resultado_error(cliente_id, order_id, exc)
