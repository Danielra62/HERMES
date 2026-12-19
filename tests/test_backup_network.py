import unittest
from unittest.mock import MagicMock, patch

from admin.core import backup_network


class BackupNetworkTests(unittest.TestCase):
    def test_sends_only_empty_backup_order_after_pinning_client_certificate(self):
        certificado = b"client-certificate"
        huella = "ef" * 32
        seguro = MagicMock()
        seguro.__enter__.return_value = seguro
        seguro.getpeercert.return_value = certificado
        contexto = MagicMock()
        contexto.wrap_socket.return_value = seguro
        conn = MagicMock()
        conn.__enter__.return_value = conn

        with (
            patch(
                "admin.core.backup_network.configurar_cliente_backup_desde_entorno",
                return_value=contexto,
            ),
            patch("admin.core.backup_network.socket.create_connection", return_value=conn),
            patch(
                "admin.core.backup_network.huella_sha256_certificado",
                return_value=huella,
            ),
            patch(
                "admin.core.backup_network.enviar_orden",
            ) as send,
            patch(
                "admin.core.backup_network.recv_exact",
                return_value=b"OK",
            ),
        ):
            result = backup_network.enviar_orden_backup("192.168.1.20", huella)

        self.assertTrue(result["ok"])
        context_kwargs = contexto.wrap_socket.call_args.kwargs
        self.assertEqual(context_kwargs["server_hostname"], "192.168.1.20")
        send.assert_called_once()
        args = send.call_args.args
        self.assertEqual(args[1], backup_network.TipoOrden.EJECUTAR_BACKUP)
        self.assertEqual(args[3], b"")
        self.assertGreater(args[2], 0)

    def test_rejects_unexpected_client_certificate_without_sending_order(self):
        seguro = MagicMock()
        seguro.__enter__.return_value = seguro
        seguro.getpeercert.return_value = b"other-certificate"
        contexto = MagicMock()
        contexto.wrap_socket.return_value = seguro
        conn = MagicMock()
        conn.__enter__.return_value = conn

        with (
            patch(
                "admin.core.backup_network.configurar_cliente_backup_desde_entorno",
                return_value=contexto,
            ),
            patch("admin.core.backup_network.socket.create_connection", return_value=conn),
            patch(
                "admin.core.backup_network.huella_sha256_certificado",
                return_value="00" * 32,
            ),
            patch("admin.core.backup_network.enviar_orden") as send,
        ):
            result = backup_network.enviar_orden_backup("192.168.1.20", "11" * 32)

        self.assertFalse(result["ok"])
        send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
