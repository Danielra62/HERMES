"""Configuración TLS mutua para el canal dedicado de backup."""

from __future__ import annotations

import hashlib
import os
import re
import ssl
from dataclasses import dataclass
from pathlib import Path


_VARIABLES_TLS = (
    "HERMES_BACKUP_TLS_CA_FILE",
    "HERMES_BACKUP_TLS_CERT_FILE",
    "HERMES_BACKUP_TLS_KEY_FILE",
)


@dataclass(frozen=True)
class BackupTLSFiles:
    ca_file: Path
    cert_file: Path
    key_file: Path


def _rutas_tls_desde_entorno(*, opcional: bool) -> BackupTLSFiles | None:
    valores = tuple(os.environ.get(nombre, "").strip() for nombre in _VARIABLES_TLS)
    if not any(valores):
        if opcional:
            return None
        raise RuntimeError(
            "Falta configurar HERMES_BACKUP_TLS_CA_FILE, "
            "HERMES_BACKUP_TLS_CERT_FILE y HERMES_BACKUP_TLS_KEY_FILE"
        )
    if not all(valores):
        raise RuntimeError(
            "La configuración TLS de backup está incompleta; se requieren "
            "CA, certificado y clave privada"
        )
    return BackupTLSFiles(*(Path(valor) for valor in valores))


def crear_contexto_servidor_backup(
    archivos: BackupTLSFiles,
) -> ssl.SSLContext:
    contexto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    contexto.minimum_version = ssl.TLSVersion.TLSv1_2
    contexto.load_cert_chain(
        certfile=str(archivos.cert_file),
        keyfile=str(archivos.key_file),
    )
    contexto.load_verify_locations(cafile=str(archivos.ca_file))
    contexto.verify_mode = ssl.CERT_REQUIRED
    return contexto


def crear_contexto_cliente_backup(
    archivos: BackupTLSFiles,
) -> ssl.SSLContext:
    contexto = ssl.create_default_context(
        ssl.Purpose.SERVER_AUTH,
        cafile=str(archivos.ca_file),
    )
    contexto.minimum_version = ssl.TLSVersion.TLSv1_2
    contexto.load_cert_chain(
        certfile=str(archivos.cert_file),
        keyfile=str(archivos.key_file),
    )
    return contexto


def huella_sha256_certificado(certificado_der: bytes) -> str:
    return hashlib.sha256(certificado_der).hexdigest()


def normalizar_huella_sha256(huella: str) -> str:
    normalizada = re.sub(r"[:-]", "", huella).lower()
    if not re.fullmatch(r"[0-9a-f]{64}", normalizada):
        raise ValueError("La huella SHA-256 debe contener exactamente 64 dígitos hex")
    return normalizada


def configurar_servidor_backup_desde_entorno() -> tuple[
    ssl.SSLContext, str
] | None:
    archivos = _rutas_tls_desde_entorno(opcional=True)
    if archivos is None:
        return None

    huella_admin = os.environ.get(
        "HERMES_BACKUP_ADMIN_CERT_SHA256", ""
    ).strip()
    if not huella_admin:
        raise RuntimeError(
            "Falta HERMES_BACKUP_ADMIN_CERT_SHA256 para fijar el certificado "
            "autorizado del admin"
        )

    return (
        crear_contexto_servidor_backup(archivos),
        normalizar_huella_sha256(huella_admin),
    )


def configurar_cliente_backup_desde_entorno() -> ssl.SSLContext:
    archivos = _rutas_tls_desde_entorno(opcional=False)
    if archivos is None:
        raise RuntimeError("La configuración TLS de backup no está disponible")
    return crear_contexto_cliente_backup(archivos)
