import os
import subprocess
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock, patch

from cliente.core import backup


class FechaFija(date):
    @classmethod
    def today(cls):
        return cls(2025, 2, 20)


class BackupCommandTests(unittest.TestCase):
    def setUp(self):
        self.proceso_anterior = backup._PROCESO_BACKUP
        backup._PROCESO_BACKUP = None

    def tearDown(self):
        backup._PROCESO_BACKUP = self.proceso_anterior

    def test_launch_uses_only_fixed_batch_path_and_working_directory(self):
        proceso = MagicMock()
        proceso.pid = 4321
        with (
            patch.object(backup, "_versiona_esta_activo", return_value=False),
            patch.object(backup, "_existe_use_bat", return_value=True),
            patch.object(backup.subprocess, "Popen", return_value=proceso) as popen,
            patch.object(backup, "_leer_estado_archivo", return_value={}),
            patch.object(backup, "_guardar_estado_local"),
            patch.dict(os.environ, {"COMSPEC": r"C:\Windows\System32\cmd.exe"}),
        ):
            proceso_iniciado = backup.iniciar_backup(123)

        self.assertIs(proceso_iniciado, proceso)
        popen.assert_called_once_with(
            [
                r"C:\Windows\System32\cmd.exe",
                "/d",
                "/c",
                str(backup.RUTA_USE_BAT),
            ],
            cwd=str(backup.DIRECTORIO_BACKUP),
            shell=False,
        )

    def test_rejects_when_versiona_is_already_running(self):
        with (
            patch.object(backup, "_versiona_esta_activo", return_value=True),
            patch.object(backup, "_existe_use_bat", return_value=True),
            patch.object(backup.subprocess, "Popen") as popen,
        ):
            with self.assertRaises(backup.BackupYaEnEjecucionError):
                backup.iniciar_backup(123)

        popen.assert_not_called()

    def test_rejects_when_batch_is_missing(self):
        with (
            patch.object(backup, "_versiona_esta_activo", return_value=False),
            patch.object(backup, "_existe_use_bat", return_value=False),
            patch.object(backup.subprocess, "Popen") as popen,
        ):
            with self.assertRaises(FileNotFoundError):
                backup.iniciar_backup(123)

        popen.assert_not_called()

    def test_process_check_uses_tasklist_without_shell(self):
        with patch.object(
            backup.subprocess,
            "run",
            return_value=subprocess.CompletedProcess(
                args=["tasklist"],
                returncode=0,
                stdout='"VersionA.exe","456","Console","1","12,000 K"\n',
                stderr="",
            ),
        ) as run:
            self.assertTrue(backup._versiona_esta_activo())

        self.assertEqual(run.call_args.args[0][0], "tasklist")
        self.assertTrue(run.call_args.kwargs["check"])
        self.assertNotIn("shell", run.call_args.kwargs)

    def test_marker_classifies_missing_old_current_future_and_invalid_dates(self):
        with tempfile.TemporaryDirectory() as directorio:
            ruta = Path(directorio) / "last_run_date.txt"
            with (
                patch.object(backup, "RUTA_MARCADOR_BACKUP", ruta),
                patch.object(backup, "date", FechaFija),
            ):
                self.assertEqual(backup._leer_marcador()["estado"], "pendiente")
                for contenido, esperado in (
                    ("2025-01-20", "pendiente"),
                    ("2025-02-14", "pendiente"),
                    ("2025-02-20", "registrado"),
                    ("2025-02-21", "desconocido"),
                    ("2025-02-30", "desconocido"),
                    ("20250220", "desconocido"),
                ):
                    ruta.write_text(contenido, encoding="utf-8")
                    with self.subTest(contenido=contenido):
                        self.assertEqual(backup._leer_marcador()["estado"], esperado)

    def test_completed_process_result_is_persisted_with_exit_code_and_marker(self):
        proceso = MagicMock()
        proceso.wait.return_value = 0
        proceso.pid = 4321
        estado = {
            "order_id": 123,
            "estado_ejecucion": "iniciado",
            "proceso_iniciado_en": "2025-02-20T12:00:00Z",
            "pid": 4321,
        }
        with (
            patch.object(backup, "_leer_estado_archivo", return_value=estado),
            patch.object(backup, "_guardar_estado_local") as guardar,
            patch.object(
                backup,
                "_leer_marcador",
                return_value={"fecha": "2025-02-20", "estado": "registrado"},
            ),
        ):
            resultado = backup.finalizar_backup(proceso, 123)

        self.assertEqual(resultado["estado_ejecucion"], "completado")
        self.assertEqual(resultado["codigo_salida"], 0)
        self.assertEqual(resultado["marcador"]["estado"], "registrado")
        guardar.assert_called_once()
        self.assertEqual(guardar.call_args.args[0]["order_id"], 123)

    def test_unknown_result_is_persisted_after_lost_completion(self):
        estado = {"order_id": 123, "estado_ejecucion": "iniciado"}
        with (
            patch.object(backup, "_leer_estado_archivo", return_value=estado),
            patch.object(backup, "_guardar_estado_local") as guardar,
            patch.object(
                backup,
                "_leer_marcador",
                return_value={"fecha": None, "estado": "pendiente"},
            ),
        ):
            resultado = backup.registrar_resultado_desconocido(
                123,
                "Se perdió la respuesta final",
            )

        self.assertEqual(resultado["estado_ejecucion"], "desconocido")
        guardar.assert_called_once()
        self.assertEqual(
            guardar.call_args.args[0]["detalle"],
            "Se perdió la respuesta final",
        )


if __name__ == "__main__":
    unittest.main()
