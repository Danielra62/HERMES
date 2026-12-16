import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from admin.core import backup_state, clients


class BackupStateTests(unittest.TestCase):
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
            VALUES (1, 'PC de laboratorio', '192.0.2.10', 1);
            """
        )
        conexion.commit()
        conexion.close()
        self.patcher_db = patch.object(clients, "RUTA_SQLITE", self.ruta)
        self.patcher_db.start()
        self.patcher_mysql = patch.dict(os.environ, {"HERMES_USE_MYSQL": "false"})
        self.patcher_mysql.start()
        backup_state.inicializar_esquema_backup()

    def tearDown(self):
        self.patcher_mysql.stop()
        self.patcher_db.stop()
        self.directorio.cleanup()

    def test_initialization_creates_table_without_enabling_lab_clients(self):
        conexion = sqlite3.connect(self.ruta)
        try:
            tablas = {
                fila[0]
                for fila in conexion.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }
            filas = conexion.execute(
                "SELECT COUNT(*) FROM backup_estado"
            ).fetchone()[0]
        finally:
            conexion.close()

        self.assertIn("backup_estado", tablas)
        self.assertEqual(filas, 0)

    def test_enabled_client_can_persist_execution_stages_and_marker(self):
        self.assertTrue(backup_state.habilitar_backup(1)["ok"])
        config = backup_state.obtener_configuracion_backup(1)
        self.assertTrue(config["ok"])
        self.assertEqual(config["ip"], "192.0.2.10")

        resultado = backup_state.actualizar_estado_backup(
            1,
            {
                "estado_ejecucion": "iniciado",
                "estado_mensual": "pendiente",
                "ultimo_order_id": 321,
                "proceso_iniciado_en": "2025-01-20T12:00:00Z",
            },
        )
        self.assertEqual(resultado, {"ok": True, "actualizado": True})

        estado = backup_state.obtener_estado_backup(1)["estado"]
        self.assertEqual(estado["estado_ejecucion"], "iniciado")
        self.assertEqual(estado["estado_mensual"], "pendiente")
        self.assertEqual(estado["ultimo_order_id"], 321)

    def test_disabled_client_cannot_be_updated_or_sent(self):
        backup_state.habilitar_backup(1)
        self.assertTrue(backup_state.deshabilitar_backup(1)["actualizado"])

        self.assertFalse(backup_state.obtener_configuracion_backup(1)["ok"])
        self.assertEqual(
            backup_state.actualizar_estado_backup(
                1,
                {"estado_ejecucion": "iniciado"},
            ),
            {"ok": True, "actualizado": False},
        )

    def test_rejects_unknown_fields_and_execution_states(self):
        backup_state.habilitar_backup(1)
        with self.assertRaisesRegex(ValueError, "no permitidos"):
            backup_state.actualizar_estado_backup(1, {"ip": "192.0.2.11"})
        with self.assertRaisesRegex(ValueError, "estado_ejecucion"):
            backup_state.actualizar_estado_backup(
                1,
                {"estado_ejecucion": "terminado"},
            )

    def test_mysql_ddl_matches_supported_client_integer_types(self):
        self.assertIn("cliente_id int(11) NOT NULL", backup_state._ddl_mysql("int(11)"))
        self.assertIn(
            "cliente_id bigint unsigned NOT NULL",
            backup_state._ddl_mysql("bigint unsigned"),
        )
        with self.assertRaisesRegex(RuntimeError, "no es compatible"):
            backup_state._ddl_mysql("varchar(20)")

    def test_unknown_retry_requires_audited_confirmation_and_active_reservation(self):
        backup_state.habilitar_backup(1)
        sin_confirmar = backup_state.reservar_ejecucion_backup(1, 101)
        self.assertTrue(sin_confirmar["requiere_confirmacion"])

        reservada = backup_state.reservar_ejecucion_backup(
            1,
            102,
            confirmar_desconocido=True,
            operador="operador-qa",
        )
        self.assertTrue(reservada["ok"])
        self.assertFalse(backup_state.reservar_ejecucion_backup(1, 103)["ok"])
        equipos = backup_state.listar_clientes_backup()["clientes"]
        self.assertEqual(equipos[0]["estado_ejecucion"], "enviando")

        conexion = sqlite3.connect(self.ruta)
        try:
            auditoria = conexion.execute(
                """
                SELECT cliente_id, order_id, estado_previo, operador
                FROM backup_confirmaciones
                """
            ).fetchone()
        finally:
            conexion.close()
        self.assertEqual(auditoria, (1, 102, "desconocido", "operador-qa"))
        self.assertTrue(backup_state.liberar_reserva_backup(1, 102)["liberado"])

    def test_startup_recovers_stale_send_as_unknown_for_operator_review(self):
        backup_state.habilitar_backup(1)
        backup_state.reservar_ejecucion_backup(
            1,
            104,
            confirmar_desconocido=True,
            operador="operador-qa",
        )
        backup_state.actualizar_estado_backup(
            1,
            {"estado_ejecucion": "iniciado"},
        )

        backup_state.inicializar_esquema_backup()

        estado = backup_state.obtener_estado_backup(1)["estado"]
        cliente = backup_state.listar_clientes_backup()["clientes"][0]
        self.assertEqual(estado["estado_ejecucion"], "desconocido")
        self.assertFalse(cliente["habilitado"] == 0)
        self.assertIn("admin se reinició", estado["detalle"])
        self.assertTrue(
            backup_state.reservar_ejecucion_backup(1, 105)["requiere_confirmacion"]
        )

    def test_cannot_disable_backup_while_a_send_is_active(self):
        backup_state.habilitar_backup(1)
        backup_state.reservar_ejecucion_backup(
            1,
            106,
            confirmar_desconocido=True,
            operador="operador-qa",
        )

        resultado = backup_state.deshabilitar_backup(1)

        self.assertFalse(resultado["ok"])
        self.assertIn("backup activo", resultado["error"])
        self.assertTrue(backup_state.liberar_reserva_backup(1, 106)["liberado"])

    def test_foreign_key_cascades_when_client_is_deleted(self):
        backup_state.habilitar_backup(1)
        conexion = clients._conexion()
        try:
            conexion.execute("DELETE FROM clientes WHERE id = 1")
            conexion.commit()
        finally:
            conexion.close()

        self.assertIsNone(backup_state.obtener_estado_backup(1)["estado"])

    def test_initialization_drops_legacy_fingerprint_column(self):
        conexion = sqlite3.connect(self.ruta)
        try:
            conexion.executescript(
                """
                DROP TABLE backup_estado;
                CREATE TABLE backup_estado (
                    cliente_id INTEGER PRIMARY KEY,
                    habilitado INTEGER NOT NULL DEFAULT 1,
                    huella_certificado CHAR(64) NOT NULL,
                    estado_ejecucion TEXT NOT NULL DEFAULT 'desconocido',
                    estado_mensual TEXT NOT NULL DEFAULT 'desconocido',
                    ultimo_order_id INTEGER,
                    orden_recibida_en TEXT,
                    proceso_iniciado_en TEXT,
                    proceso_terminado_en TEXT,
                    codigo_salida INTEGER,
                    pid INTEGER,
                    detalle TEXT,
                    fecha_marcador TEXT,
                    ultima_consulta_en TEXT,
                    FOREIGN KEY (cliente_id) REFERENCES clientes(id) ON DELETE CASCADE
                );
                INSERT INTO backup_estado (cliente_id, habilitado, huella_certificado)
                VALUES (1, 1, 'abababababababababababababababababababababababababababababababab');
                """
            )
            conexion.commit()
        finally:
            conexion.close()

        backup_state.inicializar_esquema_backup()

        conexion = sqlite3.connect(self.ruta)
        try:
            columnas = [
                fila[1]
                for fila in conexion.execute("PRAGMA table_info(backup_estado)")
            ]
        finally:
            conexion.close()

        self.assertNotIn("huella_certificado", columnas)
        self.assertTrue(backup_state.habilitar_backup(1)["ok"])


if __name__ == "__main__":
    unittest.main()
