import json
import tempfile
import unittest
from pathlib import Path

from installer.registrar_oficina import (
    guardar_registro_pendiente,
    leer_datos_repositorio,
    separar_oficina_usuario,
)
from installer.registrar_inventario import actualizar_inventario


class OfficeRegistrationTests(unittest.TestCase):
    def test_separates_office_and_user_and_replaces_underscores(self):
        self.assertEqual(
            separar_oficina_usuario("COORDINACION_CURRICULAR-IVAN_PASTOR"),
            ("COORDINACION CURRICULAR", "IVAN PASTOR"),
        )

    def test_preserves_accents_in_folder_name(self):
        self.assertEqual(
            separar_oficina_usuario("DIRECCIÓN_ACADÉMICA-JOSÉ_MUÑOZ"),
            ("DIRECCIÓN ACADÉMICA", "JOSÉ MUÑOZ"),
        )

    def test_ignores_log_folder_and_reads_single_office_folder(self):
        with tempfile.TemporaryDirectory() as temporal:
            raiz = Path(temporal)
            (raiz / "Log").mkdir()
            (raiz / "OFICINA_CENTRAL-MARIA_PEREZ").mkdir()

            self.assertEqual(
                leer_datos_repositorio(raiz),
                ("OFICINA CENTRAL", "MARIA PEREZ"),
            )

    def test_returns_none_when_repository_folder_is_absent(self):
        with tempfile.TemporaryDirectory() as temporal:
            ausente = Path(temporal) / "Repositorio"
            self.assertIsNone(leer_datos_repositorio(ausente))

    def test_rejects_multiple_non_log_subfolders(self):
        with tempfile.TemporaryDirectory() as temporal:
            raiz = Path(temporal)
            (raiz / "Log").mkdir()
            (raiz / "OFICINA_A-USUARIO_A").mkdir()
            (raiz / "OFICINA_B-USUARIO_B").mkdir()

            with self.assertRaisesRegex(ValueError, "exactamente una"):
                leer_datos_repositorio(raiz)

    def test_pending_json_is_share_compatible_and_keeps_accents(self):
        with tempfile.TemporaryDirectory() as temporal:
            ruta = guardar_registro_pendiente(
                "JOSÉ MUÑOZ",
                "172.16.20.55",
                "DIRECCIÓN ACADÉMICA",
                temporal,
            )

            datos = json.loads(ruta.read_text(encoding="utf-8"))
            self.assertEqual(
                datos,
                {
                    "instalaciones": [
                        {
                            "nombre": "JOSÉ MUÑOZ",
                            "ip": "172.16.20.55",
                            "grupo": "DIRECCIÓN ACADÉMICA",
                        }
                    ]
                },
            )

    def test_registration_updates_matching_ip_without_dropping_other_entries(self):
        with tempfile.TemporaryDirectory() as temporal:
            ruta = Path(temporal) / "registro_oficinas_hermes.json"
            ruta.write_text(
                json.dumps(
                    {
                        "instalaciones": [
                            {
                                "nombre": "Nombre anterior",
                                "ip": "172.16.20.55",
                                "grupo": "Oficina anterior",
                                "dato_adicional": "conservar",
                            },
                            {
                                "nombre": "Otra PC",
                                "ip": "172.16.20.56",
                                "grupo": "Otra oficina",
                            },
                        ]
                    }
                ),
                encoding="utf-8",
            )

            actualizar_inventario(
                ruta,
                "JOSÉ MUÑOZ",
                "172.16.20.55",
                grupo="DIRECCIÓN ACADÉMICA",
            )

            datos = json.loads(ruta.read_text(encoding="utf-8"))
            self.assertEqual(len(datos["instalaciones"]), 2)
            self.assertEqual(
                datos["instalaciones"][0],
                {
                    "nombre": "JOSÉ MUÑOZ",
                    "ip": "172.16.20.55",
                    "grupo": "DIRECCIÓN ACADÉMICA",
                    "dato_adicional": "conservar",
                },
            )
            self.assertEqual(datos["instalaciones"][1]["nombre"], "Otra PC")


if __name__ == "__main__":
    unittest.main()
