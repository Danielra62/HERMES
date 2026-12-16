import unittest
from unittest.mock import MagicMock, patch

from admin.core import backup_network
from shared.protocol import TipoOrden


class BackupNetworkTests(unittest.TestCase):
    def setUp(self):
        self.conn = MagicMock()
        self.conn.__enter__.return_value = self.conn

    def test_sends_order_waits_for_final_result_and_persists_execution(self):
        self.conn.recv.side_effect = [b"RC", b"OK"]
        resultado_remoto = {
            "order_id": 124,
            "estado_ejecucion": "completado",
            "proceso_iniciado_en": "2025-01-20T12:00:00Z",
            "proceso_terminado_en": "2025-01-20T12:01:00Z",
            "codigo_salida": 0,
            "pid": 4321,
            "detalle": None,
            "marcador": {"fecha": "2025-01-20", "estado": "registrado"},
        }
        with (
            patch(
                "admin.core.backup_network._configurar_conexion",
                return_value="192.0.2.10",
            ),
            patch(
                "admin.core.backup_network.backup_state.reservar_ejecucion_backup",
                return_value={"ok": True},
            ),
            patch("admin.core.backup_network.backup_state.liberar_reserva_backup"),
            patch(
                "admin.core.backup_network.socket.create_connection",
                return_value=self.conn,
            ),
            patch("admin.core.backup_network.secrets.randbelow", return_value=123),
            patch("admin.core.backup_network.enviar_orden") as send,
            patch(
                "admin.core.backup_network._parsear_respuesta",
                return_value=resultado_remoto,
            ),
            patch("admin.core.backup_network._persistir") as persist,
        ):
            resultado = backup_network.enviar_orden_backup(1)

        self.assertTrue(resultado["ok"])
        self.assertEqual(resultado["order_id"], 124)
        send.assert_called_once_with(
            self.conn,
            TipoOrden.EJECUTAR_BACKUP,
            124,
            b"",
        )
        self.assertEqual(
            [
                llamada.args[1]["estado_ejecucion"]
                for llamada in persist.call_args_list
                if "estado_ejecucion" in llamada.args[1]
            ],
            ["orden_recibida", "iniciado", "completado"],
        )

    def test_queries_status_and_persists_marker_classification(self):
        datos = {
            "order_id": 88,
            "estado_ejecucion": "completado",
            "proceso_iniciado_en": "2025-01-20T12:00:00Z",
            "proceso_terminado_en": "2025-01-20T12:01:00Z",
            "codigo_salida": 0,
            "pid": 4321,
            "detalle": None,
            "marcador": {"fecha": "2025-01-20", "estado": "registrado"},
        }
        with (
            patch(
                "admin.core.backup_network._configurar_conexion",
                return_value="192.0.2.10",
            ),
            patch(
                "admin.core.backup_network.socket.create_connection",
                return_value=self.conn,
            ),
            patch("admin.core.backup_network.secrets.randbelow", return_value=87),
            patch("admin.core.backup_network.enviar_orden") as send,
            patch(
                "admin.core.backup_network._parsear_respuesta",
                return_value=datos,
            ),
            patch("admin.core.backup_network._persistir") as persist,
        ):
            resultado = backup_network.consultar_estado_backup(1)

        self.assertTrue(resultado["ok"])
        send.assert_called_once_with(
            self.conn,
            TipoOrden.CONSULTAR_ESTADO_BACKUP,
            88,
            b"",
        )
        campos = persist.call_args.args[1]
        self.assertEqual(campos["estado_mensual"], "registrado")
        self.assertEqual(campos["fecha_marcador"], "2025-01-20")

    def test_lost_final_result_does_not_recover_a_different_order(self):
        self.conn.recv.side_effect = [b"RC", b"OK"]
        estado_de_otra_orden = {
            "order_id": 999,
            "estado_ejecucion": "completado",
            "marcador": {"fecha": "2025-01-20", "estado": "registrado"},
        }
        with (
            patch(
                "admin.core.backup_network._configurar_conexion",
                return_value="192.0.2.10",
            ),
            patch(
                "admin.core.backup_network.backup_state.reservar_ejecucion_backup",
                return_value={"ok": True},
            ),
            patch("admin.core.backup_network.backup_state.liberar_reserva_backup"),
            patch(
                "admin.core.backup_network.socket.create_connection",
                return_value=self.conn,
            ),
            patch(
                "admin.core.backup_network.secrets.randbelow",
                side_effect=[123, 456],
            ),
            patch("admin.core.backup_network.enviar_orden") as send,
            patch(
                "admin.core.backup_network._parsear_respuesta",
                side_effect=[TimeoutError("respuesta final perdida"), estado_de_otra_orden],
            ),
            patch("admin.core.backup_network._persistir") as persist,
        ):
            resultado = backup_network.enviar_orden_backup(1)

        self.assertFalse(resultado["ok"])
        self.assertNotIn("resultado_recuperado", resultado)
        self.assertEqual(send.call_count, 2)
        self.assertEqual(persist.call_args.args[1]["ultimo_order_id"], 124)


if __name__ == "__main__":
    unittest.main()
