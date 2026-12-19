import ssl
import unittest
from unittest.mock import MagicMock, patch

from cliente.core import backup_listener
from cliente import main as cliente_main


class BackupListenerTests(unittest.TestCase):
    def setUp(self):
        self.conn = MagicMock()
        self.seguro = MagicMock()
        self.seguro.__enter__.return_value = self.seguro
        self.contexto = MagicMock()
        self.contexto.wrap_socket.return_value = self.seguro
        self.direccion = ("192.168.1.20", 50000)
        self.huella_admin = "ab" * 32

    def test_accepts_only_empty_run_backup_order_from_pinned_admin(self):
        with (
            patch.object(
                self.seguro,
                "getpeercert",
                return_value=b"admin-certificate",
            ),
            patch(
                "cliente.core.backup_listener.huella_sha256_certificado",
                return_value=self.huella_admin,
            ),
            patch(
                "cliente.core.backup_listener.recibir_orden",
                return_value=(5, 123, b""),
            ),
            patch("cliente.core.backup_listener.iniciar_backup", return_value=4321) as start,
        ):
            backup_listener._atender_conexion(
                self.conn,
                self.direccion,
                self.contexto,
                self.huella_admin,
            )

        start.assert_called_once_with()
        self.seguro.sendall.assert_called_once_with(b"OK")

    def test_rejects_unpinned_admin_before_reading_order(self):
        with (
            patch.object(
                self.seguro,
                "getpeercert",
                return_value=b"other-certificate",
            ),
            patch(
                "cliente.core.backup_listener.huella_sha256_certificado",
                return_value="cd" * 32,
            ),
            patch("cliente.core.backup_listener.recibir_orden") as receive,
            patch("cliente.core.backup_listener.iniciar_backup") as start,
        ):
            backup_listener._atender_conexion(
                self.conn,
                self.direccion,
                self.contexto,
                self.huella_admin,
            )

        self.seguro.sendall.assert_called_once_with(b"ER")
        receive.assert_not_called()
        start.assert_not_called()

    def test_tls_handshake_failure_never_sends_plaintext_response(self):
        self.contexto.wrap_socket.side_effect = ssl.SSLError("handshake rejected")
        with patch("cliente.core.backup_listener.iniciar_backup") as start:
            backup_listener._atender_conexion(
                self.conn,
                self.direccion,
                self.contexto,
                self.huella_admin,
            )

        self.conn.sendall.assert_not_called()
        start.assert_not_called()

    def test_rejects_payload_or_different_order(self):
        with (
            patch.object(
                self.seguro,
                "getpeercert",
                return_value=b"admin-certificate",
            ),
            patch(
                "cliente.core.backup_listener.huella_sha256_certificado",
                return_value=self.huella_admin,
            ),
            patch(
                "cliente.core.backup_listener.recibir_orden",
                return_value=(5, 123, b"unexpected"),
            ),
            patch("cliente.core.backup_listener.iniciar_backup") as start,
        ):
            backup_listener._atender_conexion(
                self.conn,
                self.direccion,
                self.contexto,
                self.huella_admin,
            )

        self.seguro.sendall.assert_called_once_with(b"ER")
        start.assert_not_called()

    def test_disabled_without_certificates_does_not_bind_port(self):
        with (
            patch(
                "cliente.core.backup_listener.configurar_servidor_backup_desde_entorno",
                return_value=None,
            ),
            patch("cliente.core.backup_listener.socket.socket") as socket_factory,
        ):
            result = backup_listener.iniciar_listener_backup()

        self.assertIsNone(result)
        socket_factory.assert_not_called()

    def test_bad_backup_tls_config_does_not_disable_legacy_listener(self):
        with (
            patch(
                "cliente.main.iniciar_listener_backup",
                side_effect=RuntimeError("invalid test configuration"),
            ),
            patch("cliente.main.iniciar_listener") as legacy_listener,
        ):
            cliente_main.main()

        legacy_listener.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
