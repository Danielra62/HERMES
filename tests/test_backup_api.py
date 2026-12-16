import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from admin.core import backup_state, clients
from admin.main import app


class BackupApiTests(unittest.TestCase):
    def setUp(self):
        self.directorio = tempfile.TemporaryDirectory()
        self.ruta = Path(self.directorio.name) / "hermes.db"
        conexion = sqlite3.connect(self.ruta)
        conexion.executescript(
            """
            CREATE TABLE grupos (
                id INTEGER PRIMARY KEY,
                nombre TEXT NOT NULL
            );
            CREATE TABLE clientes (
                id INTEGER PRIMARY KEY,
                nombre TEXT NOT NULL,
                ip TEXT NOT NULL,
                grupo_id INTEGER NOT NULL REFERENCES grupos(id)
            );
            INSERT INTO grupos (id, nombre) VALUES (1, 'LAB');
            INSERT INTO clientes (id, nombre, ip, grupo_id)
            VALUES (1, 'PC1', '192.0.2.10', 1);
            """
        )
        conexion.commit()
        conexion.close()
        self.patcher_db = patch.object(clients, "RUTA_SQLITE", self.ruta)
        self.patcher_db.start()
        self.patcher_mysql = patch.dict(os.environ, {"HERMES_USE_MYSQL": "false"})
        self.patcher_mysql.start()
        backup_state.inicializar_esquema_backup()
        self.client = app.test_client()

    def tearDown(self):
        self.patcher_mysql.stop()
        self.patcher_db.stop()
        self.directorio.cleanup()

    def test_backup_equipment_list_includes_registered_clients_without_enabling(self):
        response = self.client.get("/api/backup/equipos")

        self.assertEqual(response.status_code, 200)
        datos = response.get_json()
        self.assertTrue(datos["ok"])
        self.assertEqual(len(datos["clientes"]), 1)
        self.assertEqual(datos["clientes"][0]["nombre"], "PC1")
        self.assertEqual(datos["clientes"][0]["habilitado"], 0)

    def test_enable_accepts_only_registered_client(self):
        invalido = self.client.post(
            "/api/backup/habilitar",
            json={"cliente_id": "uno"},
        )
        self.assertEqual(invalido.status_code, 400)

        habilitado = self.client.post(
            "/api/backup/habilitar",
            json={"cliente_id": 1},
        )
        self.assertEqual(habilitado.status_code, 200)

        inexistente = self.client.post(
            "/api/backup/habilitar",
            json={"cliente_id": 99},
        )
        self.assertEqual(inexistente.status_code, 404)

    def test_send_route_requires_operator_for_unknown_retry_and_passes_confirmation(self):
        missing_operator = self.client.post(
            "/api/backup/enviar",
            json={
                "cliente_ids": [1],
                "confirmar_desconocidos": [1],
                "operador": "",
            },
        )
        self.assertEqual(missing_operator.status_code, 400)

        with patch(
            "admin.app.backup_network.enviar_orden_backup",
            return_value={"ok": True, "cliente_id": 1},
        ) as send:
            response = self.client.post(
                "/api/backup/enviar",
                json={
                    "cliente_ids": [1],
                    "confirmar_desconocidos": [1],
                    "operador": "operador-qa",
                },
            )

        self.assertEqual(response.status_code, 200)
        send.assert_called_once_with(
            1,
            confirmar_desconocido=True,
            operador="operador-qa",
        )

    def test_batch_route_rejects_duplicate_or_invalid_client_ids(self):
        duplicados = self.client.post(
            "/api/backup/enviar",
            json={"cliente_ids": [1, 1]},
        )
        self.assertEqual(duplicados.status_code, 400)

        no_enteros = self.client.post(
            "/api/backup/enviar",
            json={"cliente_ids": ["1"]},
        )
        self.assertEqual(no_enteros.status_code, 400)


if __name__ == "__main__":
    unittest.main()
