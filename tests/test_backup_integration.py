import socket
import threading
import unittest
from unittest.mock import patch

from cliente.core import listener
from shared.protocol import TipoOrden, enviar_orden, recibir_orden, recv_exact


class BackupTcpIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.servidor = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.servidor.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.servidor.bind(("127.0.0.1", 0))
        self.servidor.listen()
        self.puerto = self.servidor.getsockname()[1]
        self.hilo_servidor = threading.Thread(
            target=self._aceptar_una_vez,
            daemon=True,
        )
        self.detener = threading.Event()
        self.hilo_servidor.start()

    def tearDown(self):
        self.detener.set()
        self.servidor.close()
        self.hilo_servidor.join(timeout=2)

    def _aceptar_una_vez(self):
        while not self.detener.is_set():
            try:
                conn, addr = self.servidor.accept()
            except OSError:
                return
            threading.Thread(
                target=listener._manejar_conexion,
                args=(conn, addr),
                daemon=True,
            ).start()

    def _enviar_orden(
        self,
        tipo_orden: int = TipoOrden.EJECUTAR_BACKUP,
        payload: bytes = b"",
    ) -> tuple:
        with socket.create_connection(("127.0.0.1", self.puerto), timeout=3) as conn:
            conn.settimeout(3)
            enviar_orden(conn, tipo_orden, 123, payload)
            respuesta_recibida = recv_exact(conn, 2)
            if respuesta_recibida != b"RC":
                return respuesta_recibida, None, None
            respuesta_inicio = recv_exact(conn, 2)
            if respuesta_inicio != b"OK":
                return respuesta_recibida, respuesta_inicio, None
            return respuesta_recibida, respuesta_inicio, recibir_orden(conn)

    def test_tcp_backup_order_is_accepted_with_mocked_launch(self):
        proceso = type("Proceso", (), {"pid": 9876})()
        with (
            patch("cliente.core.listener.registrar_ip_admin"),
            patch("cliente.core.listener.limpiar_temporales"),
            patch("cliente.core.listener.backup_en_ejecucion", return_value=False),
            patch("cliente.core.listener.registrar_orden_recibida"),
            patch("cliente.core.listener.iniciar_backup", return_value=proceso) as iniciar,
            patch(
                "cliente.core.listener.finalizar_backup",
                return_value={
                    "order_id": 123,
                    "estado_ejecucion": "completado",
                    "marcador": {"fecha": "2025-01-20", "estado": "registrado"},
                },
            ),
        ):
            respuesta = self._enviar_orden()

        self.assertEqual(respuesta[:2], (b"RC", b"OK"))
        self.assertEqual(respuesta[2][0], TipoOrden.RESULTADO_BACKUP)
        iniciar.assert_called_once_with(123)

    def test_nonempty_backup_payload_is_rejected(self):
        with (
            patch("cliente.core.listener.registrar_ip_admin"),
            patch("cliente.core.listener.limpiar_temporales"),
            patch("cliente.core.listener.iniciar_backup") as iniciar,
        ):
            respuesta = self._enviar_orden(TipoOrden.EJECUTAR_BACKUP, b"arbitrary-data")

        self.assertEqual(respuesta, (b"ER", None, None))
        iniciar.assert_not_called()

    def test_missing_use_bat_returns_failure_after_ack(self):
        with (
            patch("cliente.core.listener.registrar_ip_admin"),
            patch("cliente.core.listener.limpiar_temporales"),
            patch("cliente.core.listener.backup_en_ejecucion", return_value=False),
            patch("cliente.core.listener.registrar_orden_recibida"),
            patch("cliente.core.listener.registrar_fallo_inicio") as registrar_fallo,
            patch(
                "cliente.core.listener.iniciar_backup",
                side_effect=FileNotFoundError("No existe C:\\SystemScript\\use.bat"),
            ),
        ):
            respuesta = self._enviar_orden()

        self.assertEqual(respuesta, (b"RC", b"ER", None))
        registrar_fallo.assert_called_once()


if __name__ == "__main__":
    unittest.main()

