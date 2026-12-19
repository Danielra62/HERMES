import datetime
import ipaddress
import socket
import ssl
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from cliente.core import backup_listener
from shared.backup_tls import (
    BackupTLSFiles,
    crear_contexto_cliente_backup,
    crear_contexto_servidor_backup,
    huella_sha256_certificado,
)
from shared.protocol import TipoOrden, enviar_orden, recv_exact


class BackupTlsIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.directorio_temporal = tempfile.TemporaryDirectory(
            prefix="hermes-mtls-test-"
        )
        self.ruta_temporal = Path(self.directorio_temporal.name)
        self.archivos_tls, self.huella_admin = self._crear_certificados()
        self.contexto_servidor = crear_contexto_servidor_backup(
            self.archivos_tls["servidor"]
        )
        self.contexto_cliente = crear_contexto_cliente_backup(
            self.archivos_tls["admin"]
        )
        self.servidor = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.servidor.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.servidor.bind(("127.0.0.1", 0))
        self.servidor.listen()
        self.puerto = self.servidor.getsockname()[1]
        self.hilo_servidor = None

    def tearDown(self):
        self.servidor.close()
        if self.hilo_servidor is not None:
            self.hilo_servidor.join(timeout=2)
        self.directorio_temporal.cleanup()

    def _emitir_certificado(
        self,
        nombre: str,
        clave_ca,
        nombre_ca: x509.Name,
        uso: x509.ObjectIdentifier,
        *,
        incluir_ip_loopback: bool = False,
    ) -> tuple[Path, Path, bytes]:
        clave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        sujeto = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, nombre)])
        ahora = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
        builder = (
            x509.CertificateBuilder()
            .subject_name(sujeto)
            .issuer_name(nombre_ca)
            .public_key(clave.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(ahora - datetime.timedelta(minutes=1))
            .not_valid_after(ahora + datetime.timedelta(days=1))
            .add_extension(
                x509.ExtendedKeyUsage([uso]),
                critical=False,
            )
        )
        if incluir_ip_loopback:
            builder = builder.add_extension(
                x509.SubjectAlternativeName(
                    [x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
                ),
                critical=False,
            )

        certificado = builder.sign(clave_ca, hashes.SHA256())
        ruta_certificado = self.ruta_temporal / f"{nombre}.pem"
        ruta_clave = self.ruta_temporal / f"{nombre}.key"
        ruta_certificado.write_bytes(
            certificado.public_bytes(serialization.Encoding.PEM)
        )
        ruta_clave.write_bytes(
            clave.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.TraditionalOpenSSL,
                serialization.NoEncryption(),
            )
        )
        return (
            ruta_certificado,
            ruta_clave,
            certificado.public_bytes(serialization.Encoding.DER),
        )

    def _crear_certificados(self) -> tuple[dict[str, BackupTLSFiles], str]:
        clave_ca = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        nombre_ca = x509.Name(
            [x509.NameAttribute(NameOID.COMMON_NAME, "Hermes ephemeral test CA")]
        )
        ahora = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
        certificado_ca = (
            x509.CertificateBuilder()
            .subject_name(nombre_ca)
            .issuer_name(nombre_ca)
            .public_key(clave_ca.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(ahora - datetime.timedelta(minutes=1))
            .not_valid_after(ahora + datetime.timedelta(days=1))
            .add_extension(
                x509.BasicConstraints(ca=True, path_length=None),
                critical=True,
            )
            .sign(clave_ca, hashes.SHA256())
        )
        ruta_ca = self.ruta_temporal / "ca.pem"
        ruta_ca.write_bytes(certificado_ca.public_bytes(serialization.Encoding.PEM))

        ruta_cert_servidor, ruta_clave_servidor, _ = self._emitir_certificado(
            "HermesBackupClient",
            clave_ca,
            nombre_ca,
            ExtendedKeyUsageOID.SERVER_AUTH,
            incluir_ip_loopback=True,
        )
        ruta_cert_admin, ruta_clave_admin, cert_admin_der = self._emitir_certificado(
            "HermesBackupAdmin",
            clave_ca,
            nombre_ca,
            ExtendedKeyUsageOID.CLIENT_AUTH,
        )
        return (
            {
                "servidor": BackupTLSFiles(
                    ruta_ca,
                    ruta_cert_servidor,
                    ruta_clave_servidor,
                ),
                "admin": BackupTLSFiles(
                    ruta_ca,
                    ruta_cert_admin,
                    ruta_clave_admin,
                ),
            },
            huella_sha256_certificado(cert_admin_der),
        )

    def _iniciar_listener(self, huella_admin: str | None = None):
        if huella_admin is None:
            huella_admin = self.huella_admin
        self.hilo_servidor = threading.Thread(
            target=backup_listener._aceptar_conexiones,
            args=(self.servidor, self.contexto_servidor, huella_admin),
            daemon=True,
        )
        self.hilo_servidor.start()

    def _enviar_orden(
        self,
        tipo_orden: int = TipoOrden.EJECUTAR_BACKUP,
        payload: bytes = b"",
    ) -> bytes:
        with socket.create_connection(("127.0.0.1", self.puerto), timeout=3) as raw:
            raw.settimeout(3)
            with self.contexto_cliente.wrap_socket(
                raw,
                server_hostname="127.0.0.1",
            ) as seguro:
                enviar_orden(seguro, tipo_orden, 123, payload)
                return recv_exact(seguro, 2)

    def test_mtls_order_is_accepted_but_backup_launch_is_mocked(self):
        self._iniciar_listener()
        with patch(
            "cliente.core.backup_listener.iniciar_backup",
            return_value=9876,
        ) as iniciar:
            respuesta = self._enviar_orden()

        self.assertEqual(respuesta, b"OK")
        iniciar.assert_called_once_with()

    def test_admin_certificate_pin_mismatch_is_rejected(self):
        self._iniciar_listener("00" * 32)
        with patch("cliente.core.backup_listener.iniciar_backup") as iniciar:
            respuesta = self._enviar_orden()

        self.assertEqual(respuesta, b"ER")
        iniciar.assert_not_called()

    def test_other_order_and_nonempty_payload_are_rejected(self):
        self._iniciar_listener()
        with patch("cliente.core.backup_listener.iniciar_backup") as iniciar:
            respuesta_orden = self._enviar_orden(TipoOrden.MENSAJE, b"")
            respuesta_payload = self._enviar_orden(
                TipoOrden.EJECUTAR_BACKUP,
                b"arbitrary-data",
            )

        self.assertEqual(respuesta_orden, b"ER")
        self.assertEqual(respuesta_payload, b"ER")
        iniciar.assert_not_called()

    def test_client_without_certificate_cannot_authenticate(self):
        self._iniciar_listener()
        contexto_sin_certificado = ssl.create_default_context(
            ssl.Purpose.SERVER_AUTH,
            cafile=str(self.archivos_tls["admin"].ca_file),
        )
        contexto_sin_certificado.minimum_version = ssl.TLSVersion.TLSv1_2

        with (
            patch("cliente.core.backup_listener.iniciar_backup") as iniciar,
            socket.create_connection(
                ("127.0.0.1", self.puerto),
                timeout=3,
            ) as raw,
        ):
            raw.settimeout(3)
            try:
                with contexto_sin_certificado.wrap_socket(
                    raw,
                    server_hostname="127.0.0.1",
                ) as seguro:
                    self.assertNotEqual(seguro.recv(2), b"OK")
            except ssl.SSLError:
                pass

        iniciar.assert_not_called()


if __name__ == "__main__":
    unittest.main()
