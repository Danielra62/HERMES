import os
import ssl
import unittest
from unittest.mock import MagicMock, patch

from shared import backup_tls
from shared.backup_tls import BackupTLSFiles


class BackupTlsTests(unittest.TestCase):
    def test_server_configuration_is_disabled_when_no_tls_paths_exist(self):
        variables = (
            "HERMES_BACKUP_TLS_CA_FILE",
            "HERMES_BACKUP_TLS_CERT_FILE",
            "HERMES_BACKUP_TLS_KEY_FILE",
            "HERMES_BACKUP_ADMIN_CERT_SHA256",
        )
        with patch.dict(os.environ, {}, clear=False):
            for variable in variables:
                os.environ.pop(variable, None)
            self.assertIsNone(backup_tls.configurar_servidor_backup_desde_entorno())

    def test_partial_tls_configuration_fails_closed(self):
        with patch.dict(
            os.environ,
            {"HERMES_BACKUP_TLS_CA_FILE": "ca.pem"},
            clear=False,
        ):
            with self.assertRaisesRegex(RuntimeError, "incompleta"):
                backup_tls.configurar_servidor_backup_desde_entorno()

    def test_server_context_requires_client_certificates_and_tls_12(self):
        contexto = MagicMock()
        archivos = BackupTLSFiles("ca.pem", "server.pem", "server.key")
        with patch("shared.backup_tls.ssl.SSLContext", return_value=contexto) as factory:
            result = backup_tls.crear_contexto_servidor_backup(archivos)

        self.assertIs(result, contexto)
        factory.assert_called_once_with(ssl.PROTOCOL_TLS_SERVER)
        self.assertEqual(contexto.minimum_version, ssl.TLSVersion.TLSv1_2)
        self.assertEqual(contexto.verify_mode, ssl.CERT_REQUIRED)
        contexto.load_cert_chain.assert_called_once_with(
            certfile="server.pem",
            keyfile="server.key",
        )
        contexto.load_verify_locations.assert_called_once_with(cafile="ca.pem")

    def test_fingerprint_normalization_and_validation(self):
        self.assertEqual(
            backup_tls.normalizar_huella_sha256(":".join(["AB"] * 32)),
            "ab" * 32,
        )
        with self.assertRaises(ValueError):
            backup_tls.normalizar_huella_sha256("not-a-fingerprint")


if __name__ == "__main__":
    unittest.main()
