import unittest
from unittest.mock import MagicMock, patch

from cliente import main as cliente_main
from cliente.core import listener
from shared.protocol import VERSION_PROTOCOLO, TipoOrden


class BackupListenerTests(unittest.TestCase):
    def setUp(self):
        self.conn = MagicMock()
        self.conn.recv.return_value = bytes([VERSION_PROTOCOLO])
        self.direccion = ("192.168.1.20", 50000)

    def test_accepts_empty_run_backup_order_on_port_5005(self):
        with (
            patch(
                "cliente.core.listener.recibir_orden",
                return_value=(TipoOrden.EJECUTAR_BACKUP, 123, b""),
            ),
            patch("cliente.core.listener.registrar_ip_admin") as registrar_ip,
            patch("cliente.core.listener.limpiar_temporales"),
            patch("cliente.core.backup.backup_en_ejecucion", return_value=False),
            patch("cliente.core.backup.registrar_orden_recibida") as register,
            patch(
                "cliente.core.backup.iniciar_backup",
                return_value=MagicMock(pid=4321),
            ) as start,
            patch(
                "cliente.core.backup.finalizar_backup",
                return_value={"order_id": 123, "estado_ejecucion": "completado"},
            ) as finish,
            patch("cliente.core.listener.enviar_orden") as send_order,
        ):
            listener._manejar_conexion(self.conn, self.direccion)

        registrar_ip.assert_called_once_with("192.168.1.20")
        register.assert_called_once_with(123)
        start.assert_called_once_with(123)
        finish.assert_called_once()
        self.assertEqual(
            [llamada.args[0] for llamada in self.conn.sendall.call_args_list],
            [b"RC", b"OK"],
        )
        self.assertEqual(
            send_order.call_args.args[1],
            TipoOrden.RESULTADO_BACKUP,
        )

    def test_rejects_nonempty_backup_payload(self):
        with (
            patch(
                "cliente.core.listener.recibir_orden",
                return_value=(TipoOrden.EJECUTAR_BACKUP, 123, b"unexpected"),
            ),
            patch("cliente.core.listener.registrar_ip_admin"),
            patch("cliente.core.listener.limpiar_temporales"),
            patch("cliente.core.backup.iniciar_backup") as start,
        ):
            listener._manejar_conexion(self.conn, self.direccion)

        self.conn.sendall.assert_called_once_with(b"ER")
        start.assert_not_called()

    def test_answers_status_query_without_starting_backup(self):
        with (
            patch(
                "cliente.core.listener.recibir_orden",
                return_value=(TipoOrden.CONSULTAR_ESTADO_BACKUP, 123, b""),
            ),
            patch("cliente.core.listener.registrar_ip_admin"),
            patch("cliente.core.listener.limpiar_temporales"),
            patch(
                "cliente.core.backup.obtener_estado_backup",
                return_value={"estado_ejecucion": "desconocido"},
            ),
            patch("cliente.core.backup.iniciar_backup") as start,
            patch("cliente.core.listener.enviar_orden") as send_order,
        ):
            listener._manejar_conexion(self.conn, self.direccion)

        start.assert_not_called()
        self.assertEqual(
            send_order.call_args.args[1],
            TipoOrden.RESPUESTA_ESTADO_BACKUP,
        )

    def test_rejects_a_second_backup_without_overwriting_current_order(self):
        with (
            patch(
                "cliente.core.listener.recibir_orden",
                return_value=(TipoOrden.EJECUTAR_BACKUP, 456, b""),
            ),
            patch("cliente.core.listener.registrar_ip_admin"),
            patch("cliente.core.listener.limpiar_temporales"),
            patch("cliente.core.backup.backup_en_ejecucion", return_value=True),
            patch("cliente.core.backup.registrar_orden_recibida") as register,
            patch("cliente.core.backup.iniciar_backup") as start,
        ):
            listener._manejar_conexion(self.conn, self.direccion)

        self.conn.sendall.assert_called_once_with(b"ER")
        register.assert_not_called()
        start.assert_not_called()

    def test_client_main_starts_unified_listener(self):
        with patch("cliente.main.iniciar_listener") as unified_listener:
            cliente_main.main()

        unified_listener.assert_called_once_with()

    def test_salon_main_starts_listener_without_backup_support(self):
        from cliente import main_salones

        with patch("cliente.main_salones.iniciar_listener") as unified_listener:
            main_salones.main()

        unified_listener.assert_called_once_with(permitir_backup=False)

    def test_salon_listener_rejects_backup_order(self):
        with (
            patch(
                "cliente.core.listener.recibir_orden",
                return_value=(TipoOrden.EJECUTAR_BACKUP, 123, b""),
            ),
            patch("cliente.core.listener.registrar_ip_admin") as registrar_ip,
            patch("cliente.core.listener.limpiar_temporales"),
            patch("cliente.core.backup.iniciar_backup") as start,
        ):
            listener._manejar_conexion(
                self.conn,
                self.direccion,
                permitir_backup=False,
            )

        self.conn.sendall.assert_called_once_with(b"ER")
        registrar_ip.assert_not_called()
        start.assert_not_called()


if __name__ == "__main__":
    unittest.main()
