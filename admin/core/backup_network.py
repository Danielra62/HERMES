"""Emisión mTLS de la única orden remota habilitada: iniciar el backup."""

from __future__ import annotations

import secrets
import socket
import ssl

from shared.backup_tls import (
    configurar_cliente_backup_desde_entorno,
    huella_sha256_certificado,
    normalizar_huella_sha256,
)
from shared.constants import PUERTO_BACKUP, TIMEOUT
from shared.protocol import TipoOrden, enviar_orden, recv_exact


def enviar_orden_backup(
    ip: str,
    huella_certificado_cliente: str,
    *,
    timeout: float = TIMEOUT,
) -> dict[str, object]:
    """Envía la orden vacía EJECUTAR_BACKUP y fija la identidad del cliente."""
    if not ip or timeout <= 0:
        raise ValueError("Se requiere una IP y un timeout positivo")
    huella_esperada = normalizar_huella_sha256(huella_certificado_cliente)
    contexto = configurar_cliente_backup_desde_entorno()
    order_id = secrets.randbelow(0xFFFFFFFF) + 1

    try:
        with socket.create_connection((ip, PUERTO_BACKUP), timeout=timeout) as conn:
            conn.settimeout(timeout)
            with contexto.wrap_socket(conn, server_hostname=ip) as seguro:
                certificado = seguro.getpeercert(binary_form=True)
                if (
                    not certificado
                    or huella_sha256_certificado(certificado) != huella_esperada
                ):
                    raise ssl.SSLError(
                        "El certificado del cliente no coincide con el equipo seleccionado"
                    )

                enviar_orden(
                    seguro,
                    TipoOrden.EJECUTAR_BACKUP,
                    order_id,
                    b"",
                )
                respuesta = recv_exact(seguro, 2)

        if respuesta != b"OK":
            return {
                "ip": ip,
                "ok": False,
                "order_id": order_id,
                "error": f"ACK de backup inesperado: {respuesta!r}",
            }
        return {
            "ip": ip,
            "ok": True,
            "order_id": order_id,
            "respuesta": "OK",
        }
    except (OSError, ssl.SSLError, ConnectionError, ValueError) as exc:
        return {
            "ip": ip,
            "ok": False,
            "order_id": order_id,
            "error": str(exc),
        }
