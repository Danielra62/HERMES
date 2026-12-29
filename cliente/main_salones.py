"""Arranque de HERMES para salones, sin capacidad de ejecutar backups."""

from cliente.core.listener import iniciar_listener


def main() -> None:
    print("=== CLIENTE HERMES (SALONES) ===")
    iniciar_listener(permitir_backup=False)


if __name__ == "__main__":
    main()
