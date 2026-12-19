import os
import subprocess
import unittest
from unittest.mock import MagicMock, patch

from cliente.core import backup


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
            patch.dict(os.environ, {"COMSPEC": r"C:\Windows\System32\cmd.exe"}),
        ):
            pid = backup.iniciar_backup()

        self.assertEqual(pid, 4321)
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
                backup.iniciar_backup()

        popen.assert_not_called()

    def test_rejects_when_batch_is_missing(self):
        with (
            patch.object(backup, "_versiona_esta_activo", return_value=False),
            patch.object(backup, "_existe_use_bat", return_value=False),
            patch.object(backup.subprocess, "Popen") as popen,
        ):
            with self.assertRaises(FileNotFoundError):
                backup.iniciar_backup()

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


if __name__ == "__main__":
    unittest.main()
