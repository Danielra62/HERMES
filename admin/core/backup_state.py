"""Persistencia opcional del estado de backup por cliente habilitado."""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any

from admin.core import clients


_CAMPOS_ACTUALIZABLES = {
    "habilitado",
    "estado_ejecucion",
    "estado_mensual",
    "ultimo_order_id",
    "orden_recibida_en",
    "proceso_iniciado_en",
    "proceso_terminado_en",
    "codigo_salida",
    "pid",
    "detalle",
    "fecha_marcador",
    "ultima_consulta_en",
}
_ESTADOS_EJECUCION = {
    "desconocido",
    "orden_recibida",
    "iniciado",
    "completado",
    "fallido",
}
_ESTADOS_MENSUALES = {"desconocido", "pendiente", "registrado"}


def _ddl_sqlite() -> str:
    return """
        CREATE TABLE IF NOT EXISTS backup_estado (
            cliente_id INTEGER PRIMARY KEY,
            habilitado INTEGER NOT NULL DEFAULT 1
                CHECK (habilitado IN (0, 1)),
            estado_ejecucion TEXT NOT NULL DEFAULT 'desconocido'
                CHECK (estado_ejecucion IN (
                    'desconocido', 'orden_recibida', 'iniciado',
                    'completado', 'fallido'
                )),
            estado_mensual TEXT NOT NULL DEFAULT 'desconocido'
                CHECK (estado_mensual IN (
                    'desconocido', 'pendiente', 'registrado'
                )),
            ultimo_order_id INTEGER,
            orden_recibida_en TEXT,
            proceso_iniciado_en TEXT,
            proceso_terminado_en TEXT,
            codigo_salida INTEGER,
            pid INTEGER,
            detalle TEXT,
            fecha_marcador TEXT,
            ultima_consulta_en TEXT,
            FOREIGN KEY (cliente_id)
                REFERENCES clientes(id) ON DELETE CASCADE
        )
    """


def _ddl_confirmaciones_sqlite() -> str:
    return """
        CREATE TABLE IF NOT EXISTS backup_confirmaciones (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cliente_id INTEGER NOT NULL,
            order_id INTEGER NOT NULL,
            estado_previo TEXT NOT NULL,
            confirmado_en TEXT NOT NULL,
            operador TEXT NOT NULL,
            FOREIGN KEY (cliente_id)
                REFERENCES clientes(id) ON DELETE CASCADE
        )
    """


def _ddl_envios_activos_sqlite() -> str:
    return """
        CREATE TABLE IF NOT EXISTS backup_envios_activos (
            cliente_id INTEGER PRIMARY KEY,
            order_id INTEGER NOT NULL,
            iniciado_en TEXT NOT NULL,
            FOREIGN KEY (cliente_id)
                REFERENCES clientes(id) ON DELETE CASCADE
        )
    """


def _ddl_mysql(cliente_id_tipo: str) -> str:
    if not re.fullmatch(
        r"(?:tinyint|smallint|mediumint|int|bigint)(?:\(\d+\))?(?: unsigned)?",
        cliente_id_tipo.lower(),
    ):
        raise RuntimeError(
            "El tipo de clientes.id no es compatible con backup_estado: "
            f"{cliente_id_tipo}"
        )
    return """
        CREATE TABLE IF NOT EXISTS backup_estado (
            cliente_id {cliente_id_tipo} NOT NULL,
            habilitado TINYINT NOT NULL DEFAULT 1,
            estado_ejecucion VARCHAR(24) NOT NULL DEFAULT 'desconocido',
            estado_mensual VARCHAR(16) NOT NULL DEFAULT 'desconocido',
            ultimo_order_id BIGINT,
            orden_recibida_en VARCHAR(32),
            proceso_iniciado_en VARCHAR(32),
            proceso_terminado_en VARCHAR(32),
            codigo_salida INTEGER,
            pid INTEGER,
            detalle TEXT,
            fecha_marcador DATE,
            ultima_consulta_en VARCHAR(32),
            PRIMARY KEY (cliente_id),
            CONSTRAINT fk_backup_estado_cliente
                FOREIGN KEY (cliente_id)
                REFERENCES clientes(id) ON DELETE CASCADE
        ) ENGINE=InnoDB
    """.format(cliente_id_tipo=cliente_id_tipo)


def _ddl_confirmaciones_mysql(cliente_id_tipo: str) -> str:
    return """
        CREATE TABLE IF NOT EXISTS backup_confirmaciones (
            id BIGINT NOT NULL AUTO_INCREMENT,
            cliente_id {cliente_id_tipo} NOT NULL,
            order_id BIGINT NOT NULL,
            estado_previo VARCHAR(24) NOT NULL,
            confirmado_en VARCHAR(32) NOT NULL,
            operador VARCHAR(120) NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT fk_backup_confirmaciones_cliente
                FOREIGN KEY (cliente_id)
                REFERENCES clientes(id) ON DELETE CASCADE
        ) ENGINE=InnoDB
    """.format(cliente_id_tipo=cliente_id_tipo)


def _ddl_envios_activos_mysql(cliente_id_tipo: str) -> str:
    return """
        CREATE TABLE IF NOT EXISTS backup_envios_activos (
            cliente_id {cliente_id_tipo} NOT NULL,
            order_id BIGINT NOT NULL,
            iniciado_en VARCHAR(32) NOT NULL,
            PRIMARY KEY (cliente_id),
            CONSTRAINT fk_backup_envios_activos_cliente
                FOREIGN KEY (cliente_id)
                REFERENCES clientes(id) ON DELETE CASCADE
        ) ENGINE=InnoDB
    """.format(cliente_id_tipo=cliente_id_tipo)


def inicializar_esquema_backup() -> None:
    """Crea la tabla sin añadir columnas ni filas a clientes existentes."""
    conexion = clients._conexion()
    cursor = None
    try:
        cursor = clients._cursor(conexion, dictionary=True)
        if isinstance(conexion, sqlite3.Connection):
            cursor.execute(_ddl_sqlite())
            cursor.execute(_ddl_confirmaciones_sqlite())
            cursor.execute(_ddl_envios_activos_sqlite())
            cursor.execute("PRAGMA table_info(backup_estado)")
            columnas_backup = {
                fila["name"] if isinstance(fila, Mapping) else fila[1]
                for fila in cursor.fetchall()
            }
            if "huella_certificado" in columnas_backup:
                cursor.execute(
                    "ALTER TABLE backup_estado DROP COLUMN huella_certificado"
                )
        else:
            cursor.execute("SHOW COLUMNS FROM clientes")
            columnas = cursor.fetchall()
            id_cliente = next(
                (
                    columna
                    for columna in columnas
                    if (
                        columna.get("Field")
                        if isinstance(columna, Mapping)
                        else columna[0]
                    )
                    == "id"
                ),
                None,
            )
            if id_cliente is None:
                raise RuntimeError("No se encontró clientes.id en MySQL")
            tipo_id = (
                id_cliente.get("Type")
                if isinstance(id_cliente, Mapping)
                else id_cliente[1]
            )
            cursor.execute(_ddl_mysql(str(tipo_id)))
            cursor.execute(_ddl_confirmaciones_mysql(str(tipo_id)))
            cursor.execute(_ddl_envios_activos_mysql(str(tipo_id)))
            cursor.execute(
                "SHOW COLUMNS FROM backup_estado LIKE 'huella_certificado'"
            )
            if cursor.fetchone() is not None:
                cursor.execute(
                    "ALTER TABLE backup_estado DROP COLUMN huella_certificado"
                )
        cursor.execute(
            """
            UPDATE backup_estado
            SET estado_ejecucion = 'desconocido',
                detalle = 'El admin se reinició durante el envío; requiere revisión'
            WHERE cliente_id IN (
                SELECT cliente_id FROM backup_envios_activos
            )
            """
        )
        cursor.execute("DELETE FROM backup_envios_activos")
        conexion.commit()
    except clients.ERRORES_BD:
        conexion.rollback()
        raise
    finally:
        if cursor is not None:
            cursor.close()
        if not clients._cerrada(conexion):
            conexion.close()


def habilitar_backup(cliente_id: int) -> dict[str, Any]:
    if type(cliente_id) is not int or cliente_id <= 0:
        raise ValueError("cliente_id debe ser un entero positivo")
    conexion = None
    cursor = None
    try:
        conexion = clients._conexion()
        cursor = clients._cursor(conexion, dictionary=True)
        cursor.execute("SELECT id FROM clientes WHERE id = ?", (cliente_id,))
        if cursor.fetchone() is None:
            return {"ok": False, "error": f"No existe el cliente id={cliente_id}"}
        cursor.execute(
            "SELECT 1 FROM backup_envios_activos WHERE cliente_id = ?",
            (cliente_id,),
        )
        if cursor.fetchone() is not None:
            return {
                "ok": False,
                "error": "No se puede modificar un equipo con un backup activo",
            }

        if isinstance(conexion, sqlite3.Connection):
            cursor.execute(
                """
                INSERT INTO backup_estado (cliente_id, habilitado)
                VALUES (?, 1)
                ON CONFLICT(cliente_id) DO UPDATE SET
                    habilitado = 1
                """,
                (cliente_id,),
            )
        else:
            cursor.execute(
                """
                INSERT INTO backup_estado (cliente_id, habilitado)
                VALUES (?, 1)
                ON DUPLICATE KEY UPDATE
                    habilitado = 1
                """,
                (cliente_id,),
            )
        conexion.commit()
        return {"ok": True}
    except clients.ERRORES_BD as exc:
        if conexion is not None:
            conexion.rollback()
        return {"ok": False, "error": f"No se pudo habilitar backup: {exc}"}
    finally:
        if cursor is not None:
            cursor.close()
        if conexion is not None and not clients._cerrada(conexion):
            conexion.close()


def deshabilitar_backup(cliente_id: int) -> dict[str, Any]:
    if type(cliente_id) is not int or cliente_id <= 0:
        raise ValueError("cliente_id debe ser un entero positivo")
    conexion = None
    cursor = None
    try:
        conexion = clients._conexion()
        cursor = clients._cursor(conexion, dictionary=True)
        cursor.execute(
            "SELECT 1 FROM backup_envios_activos WHERE cliente_id = ?",
            (cliente_id,),
        )
        if cursor.fetchone() is not None:
            conexion.rollback()
            return {
                "ok": False,
                "error": "No se puede deshabilitar un equipo con un backup activo",
            }
        cursor.execute(
            "UPDATE backup_estado SET habilitado = 0 WHERE cliente_id = ?",
            (cliente_id,),
        )
        actualizado = cursor.rowcount > 0
        conexion.commit()
        return {"ok": True, "actualizado": actualizado}
    except clients.ERRORES_BD as exc:
        if conexion is not None:
            conexion.rollback()
        return {"ok": False, "error": f"No se pudo deshabilitar backup: {exc}"}
    finally:
        if cursor is not None:
            cursor.close()
        if conexion is not None and not clients._cerrada(conexion):
            conexion.close()


def obtener_configuracion_backup(cliente_id: int) -> dict[str, Any]:
    conexion = None
    cursor = None
    try:
        conexion = clients._conexion()
        cursor = clients._cursor(conexion, dictionary=True)
        cursor.execute(
            """
            SELECT c.id, c.nombre, c.ip
            FROM clientes AS c
            JOIN backup_estado AS b ON b.cliente_id = c.id
            WHERE c.id = ? AND b.habilitado = 1
            """,
            (cliente_id,),
        )
        fila = cursor.fetchone()
        if fila is None:
            return {
                "ok": False,
                "error": f"El cliente id={cliente_id} no está habilitado para backup",
            }
        return {"ok": True, **dict(fila)}
    except clients.ERRORES_BD as exc:
        return {"ok": False, "error": f"No se pudo leer la configuración de backup: {exc}"}
    finally:
        if cursor is not None:
            cursor.close()
        if conexion is not None and not clients._cerrada(conexion):
            conexion.close()


def obtener_estado_backup(cliente_id: int) -> dict[str, Any]:
    conexion = None
    cursor = None
    try:
        conexion = clients._conexion()
        cursor = clients._cursor(conexion, dictionary=True)
        cursor.execute(
            "SELECT * FROM backup_estado WHERE cliente_id = ?",
            (cliente_id,),
        )
        fila = cursor.fetchone()
        return {"ok": True, "estado": dict(fila) if fila is not None else None}
    except clients.ERRORES_BD as exc:
        return {"ok": False, "error": f"No se pudo leer el estado de backup: {exc}"}
    finally:
        if cursor is not None:
            cursor.close()
        if conexion is not None and not clients._cerrada(conexion):
            conexion.close()


def listar_clientes_backup() -> dict[str, Any]:
    conexion = None
    cursor = None
    try:
        conexion = clients._conexion()
        cursor = clients._cursor(conexion, dictionary=True)
        cursor.execute(
            """
            SELECT c.id AS cliente_id, c.nombre, c.ip, g.nombre AS grupo,
                   COALESCE(b.habilitado, 0) AS habilitado,
                   CASE WHEN b.cliente_id IS NULL THEN 0 ELSE 1 END
                       AS backup_configurado,
                   CASE WHEN a.cliente_id IS NOT NULL THEN 'enviando'
                        ELSE b.estado_ejecucion END AS estado_ejecucion,
                   b.estado_mensual, b.ultimo_order_id,
                   b.orden_recibida_en, b.proceso_iniciado_en,
                   b.proceso_terminado_en, b.codigo_salida, b.pid, b.detalle,
                   b.fecha_marcador, b.ultima_consulta_en
            FROM clientes AS c
            JOIN grupos AS g ON g.id = c.grupo_id
            LEFT JOIN backup_estado AS b ON b.cliente_id = c.id
            LEFT JOIN backup_envios_activos AS a ON a.cliente_id = c.id
            ORDER BY g.nombre, c.nombre, c.id
            """
        )
        return {"ok": True, "clientes": [dict(fila) for fila in cursor.fetchall()]}
    except clients.ERRORES_BD as exc:
        return {
            "ok": False,
            "error": f"No se pudo listar el estado de backup: {exc}",
        }
    finally:
        if cursor is not None:
            cursor.close()
        if conexion is not None and not clients._cerrada(conexion):
            conexion.close()


def reservar_ejecucion_backup(
    cliente_id: int,
    order_id: int,
    *,
    confirmar_desconocido: bool = False,
    operador: str = "",
) -> dict[str, Any]:
    if type(cliente_id) is not int or cliente_id <= 0:
        raise ValueError("cliente_id debe ser un entero positivo")
    if type(order_id) is not int or not 1 <= order_id <= 0xFFFFFFFF:
        raise ValueError("order_id debe ser un entero v2 válido")
    if type(confirmar_desconocido) is not bool:
        raise ValueError("confirmar_desconocido debe ser booleano")
    operador = operador.strip()
    if confirmar_desconocido and not operador:
        raise ValueError("Indica quién confirma el reintento de estado desconocido")
    if len(operador) > 120:
        raise ValueError("El nombre del operador no puede superar 120 caracteres")

    conexion = None
    cursor = None
    try:
        conexion = clients._conexion()
        cursor = clients._cursor(conexion, dictionary=True)
        if isinstance(conexion, sqlite3.Connection):
            cursor.execute("BEGIN IMMEDIATE")
        else:
            conexion.start_transaction()
        cursor.execute(
            """
            SELECT b.estado_ejecucion
            FROM backup_estado AS b
            WHERE b.cliente_id = ? AND b.habilitado = 1
            """,
            (cliente_id,),
        )
        fila = cursor.fetchone()
        if fila is None:
            conexion.rollback()
            return {
                "ok": False,
                "error": f"El cliente id={cliente_id} no está habilitado para backup",
            }

        estado_previo = fila["estado_ejecucion"]
        cursor.execute(
            "SELECT 1 FROM backup_envios_activos WHERE cliente_id = ?",
            (cliente_id,),
        )
        if cursor.fetchone() is not None or estado_previo in {
            "orden_recibida",
            "iniciado",
        }:
            conexion.rollback()
            return {
                "ok": False,
                "activo": True,
                "error": "Ya hay una ejecución de backup activa para este equipo",
            }
        if estado_previo == "desconocido" and not confirmar_desconocido:
            conexion.rollback()
            return {
                "ok": False,
                "requiere_confirmacion": True,
                "error": "El resultado anterior es desconocido; requiere revisión",
            }
        if estado_previo == "desconocido":
            cursor.execute(
                """
                INSERT INTO backup_confirmaciones
                    (cliente_id, order_id, estado_previo, confirmado_en, operador)
                VALUES (?, ?, ?, ?, ?)
                """,
                (cliente_id, order_id, estado_previo, _timestamp_utc(), operador),
            )
        cursor.execute(
            """
            UPDATE backup_estado
            SET ultimo_order_id = ?,
                orden_recibida_en = NULL,
                proceso_iniciado_en = NULL,
                proceso_terminado_en = NULL,
                codigo_salida = NULL,
                pid = NULL,
                detalle = NULL
            WHERE cliente_id = ? AND habilitado = 1
            """,
            (order_id, cliente_id),
        )
        cursor.execute(
            """
            INSERT INTO backup_envios_activos (cliente_id, order_id, iniciado_en)
            VALUES (?, ?, ?)
            """,
            (cliente_id, order_id, _timestamp_utc()),
        )
        conexion.commit()
        return {"ok": True, "estado_previo": estado_previo}
    except clients.ERRORES_INTEGRIDAD:
        if conexion is not None:
            conexion.rollback()
        return {
            "ok": False,
            "activo": True,
            "error": "Ya hay una ejecución de backup activa para este equipo",
        }
    except clients.ERRORES_BD as exc:
        if conexion is not None:
            conexion.rollback()
        return {"ok": False, "error": f"No se pudo reservar el backup: {exc}"}
    finally:
        if cursor is not None:
            cursor.close()
        if conexion is not None and not clients._cerrada(conexion):
            conexion.close()


def liberar_reserva_backup(cliente_id: int, order_id: int) -> dict[str, Any]:
    conexion = None
    cursor = None
    try:
        conexion = clients._conexion()
        cursor = clients._cursor(conexion, dictionary=True)
        cursor.execute(
            """
            DELETE FROM backup_envios_activos
            WHERE cliente_id = ? AND order_id = ?
            """,
            (cliente_id, order_id),
        )
        liberado = cursor.rowcount > 0
        conexion.commit()
        return {"ok": True, "liberado": liberado}
    except clients.ERRORES_BD as exc:
        if conexion is not None:
            conexion.rollback()
        return {"ok": False, "error": f"No se pudo liberar el envío activo: {exc}"}
    finally:
        if cursor is not None:
            cursor.close()
        if conexion is not None and not clients._cerrada(conexion):
            conexion.close()


def _timestamp_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace(
        "+00:00",
        "Z",
    )


def actualizar_estado_backup(
    cliente_id: int,
    campos: Mapping[str, Any],
) -> dict[str, Any]:
    if type(cliente_id) is not int or cliente_id <= 0:
        raise ValueError("cliente_id debe ser un entero positivo")
    if not campos:
        raise ValueError("Se requiere al menos un campo para actualizar")
    desconocidos = set(campos) - _CAMPOS_ACTUALIZABLES
    if desconocidos:
        raise ValueError(
            "Campos de estado no permitidos: " + ", ".join(sorted(desconocidos))
        )
    if (
        "estado_ejecucion" in campos
        and campos["estado_ejecucion"] not in _ESTADOS_EJECUCION
    ):
        raise ValueError("estado_ejecucion no es válido")
    if (
        "estado_mensual" in campos
        and campos["estado_mensual"] not in _ESTADOS_MENSUALES
    ):
        raise ValueError("estado_mensual no es válido")

    columnas = tuple(campos)
    asignaciones = ", ".join(f"{columna} = ?" for columna in columnas)
    valores = tuple(campos[columna] for columna in columnas) + (cliente_id,)
    conexion = None
    cursor = None
    try:
        conexion = clients._conexion()
        cursor = clients._cursor(conexion, dictionary=True)
        cursor.execute(
            f"""
            UPDATE backup_estado
            SET {asignaciones}
            WHERE cliente_id = ? AND habilitado = 1
            """,
            valores,
        )
        actualizado = cursor.rowcount > 0
        conexion.commit()
        return {"ok": True, "actualizado": actualizado}
    except clients.ERRORES_BD as exc:
        if conexion is not None:
            conexion.rollback()
        return {"ok": False, "error": f"No se pudo actualizar estado de backup: {exc}"}
    finally:
        if cursor is not None:
            cursor.close()
        if conexion is not None and not clients._cerrada(conexion):
            conexion.close()
