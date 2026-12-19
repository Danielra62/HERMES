"""Listener mTLS dedicado a la orden fija de inicio del backup."""

from __future__ import annotations

import socket
import ssl
import subprocess
import threading

from cliente.core.backup import iniciar_backup
from shared.backup_tls import (
    configurar_servidor_backup_desde_entorno,
    huella_sha256_certificado,
)
from shared.constants import PUERTO_BACKUP, TIMEOUT
from shared.protocol import TipoOrden, recibir_orden


HOST = "0.0.0.0"
_LOCK_INICIO = threading.Lock()
_SERVIDOR: socket.socket | None = None
_HILO: threading.Thread | None = None


def _atender_conexion(
    conn: socket.socket,
    direccion: tuple[str, int],
    contexto: ssl.SSLContext,
    huella_admin: str,
) -> None:
    try:
        conn.settimeout(TIMEOUT)
        with contexto.wrap_socket(conn, server_side=True) as seguro:
            certificado = seguro.getpeercert(binary_form=True)
            if not certificado or huella_sha256_certificado(certificado) != huella_admin:
                seguro.sendall(b"ER")
                print(f"[BACKUP][RECHAZADO] Certificado admin no autorizado: {direccion[0]}")
                return

            try:
                tipo_orden, order_id, payload = recibir_orden(seguro)
            except (ConnectionError, ValueError) as exc:
                print(f"[BACKUP][RECHAZADO] Orden malformada de {direccion[0]}: {exc}")
                seguro.sendall(b"ER")
                return
            if tipo_orden != TipoOrden.EJECUTAR_BACKUP or payload:
                seguro.sendall(b"ER")
                print(
                    f"[BACKUP][RECHAZADO] Orden inválida de {direccion[0]} "
                    f"(order_id={order_id})"
                )
                return

            try:
                pid = iniciar_backup()
            except (
                OSError,
                RuntimeError,
                subprocess.SubprocessError,
                ValueError,
            ) as exc:
                print(f"[BACKUP][ERROR] No se pudo iniciar el proceso: {exc}")
                seguro.sendall(b"ER")
                return
            seguro.sendall(b"OK")
            print(
                f"[BACKUP] Orden aceptada de {direccion[0]} "
                f"(order_id={order_id}, pid={pid})"
            )
    except (OSError, ssl.SSLError, ConnectionError, ValueError) as exc:
        print(f"[BACKUP][ERROR] Conexión de {direccion[0]}: {exc}")
    finally:
        conn.close()


def _aceptar_conexiones(
    servidor: socket.socket,
    contexto: ssl.SSLContext,
    huella_admin: str,
) -> None:
    while True:
        try:
            conn, direccion = servidor.accept()
        except OSError as exc:
            print(f"[BACKUP][ERROR] Listener detenido: {exc}")
            return

        threading.Thread(
            target=_atender_conexion,
            args=(conn, direccion, contexto, huella_admin),
            name=f"HermesBackup-{direccion[0]}",
            daemon=True,
        ).start()


def iniciar_listener_backup() -> threading.Thread | None:
    """Inicia 5007 solo si el cliente tiene configuración mTLS completa."""
    global _SERVIDOR, _HILO

    with _LOCK_INICIO:
        if _HILO is not None and _HILO.is_alive():
            return _HILO

        configuracion = configurar_servidor_backup_desde_entorno()
        if configuracion is None:
            print("[BACKUP] Listener mTLS deshabilitado: no hay certificados configurados")
            return None
        contexto, huella_admin = configuracion

        servidor = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            servidor.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            servidor.bind((HOST, PUERTO_BACKUP))
            servidor.listen()
        except OSError:
            servidor.close()
            raise

        hilo = threading.Thread(
            target=_aceptar_conexiones,
            args=(servidor, contexto, huella_admin),
            name="HermesBackupListener",
            daemon=True,
        )
        _SERVIDOR = servidor
        _HILO = hilo
        hilo.start()
        print(f"[BACKUP] Listener mTLS escuchando en {HOST}:{PUERTO_BACKUP}")
        return hilo
