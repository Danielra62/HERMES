import ssl

from cliente.core.listener import iniciar_listener
from cliente.core.backup_listener import iniciar_listener_backup


def main():
    print("=== CLIENTE HERMES ===")
    try:
        iniciar_listener_backup()
    except (OSError, RuntimeError, ssl.SSLError, ValueError) as exc:
        print(
            "[BACKUP][ERROR] No se pudo iniciar el listener mTLS; "
            f"el canal normal continúa y el backup remoto queda deshabilitado: {exc}"
        )
    iniciar_listener()


if __name__ == "__main__":
    main()