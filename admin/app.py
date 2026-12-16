"""Endpoints HTTP del administrador HERMES."""

import ipaddress
import uuid
from concurrent.futures import ThreadPoolExecutor
from collections.abc import Callable
from typing import Any

from flask import Blueprint, jsonify, request

from admin.core import (
    backup_network,
    backup_state,
    clients,
    image_processing,
    messaging,
    order_delivery,
)
from shared.constants import ICONOS


api = Blueprint("api", __name__, url_prefix="/api")


def _datos_json() -> dict:
    return request.get_json(silent=True) or {}


def _ejecutar_envio(accion: Callable[[], Any]):
    try:
        return accion()
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    except (RuntimeError, OSError) as exc:
        print(f"[API][ERROR] No se pudo enviar la orden: {exc}")
        return jsonify({"ok": False, "error": str(exc)}), 500
    except clients.ERRORES_BD as exc:
        print(f"[API][ERROR] No se pudo persistir la orden: {exc}")
        return jsonify({"ok": False, "error": str(exc)}), 500


@api.get("/clientes")
def get_clientes():
    return jsonify(clients.obtener_grupos())


@api.get("/clientes/total")
def get_total_clientes():
    return jsonify(clients.total_clientes())


@api.post("/clientes")
def add_cliente():
    datos = _datos_json()
    resultado = clients.agregar_cliente(
        datos.get("grupo", ""),
        datos.get("nombre", ""),
        datos.get("ip", ""),
    )
    return jsonify(resultado)


@api.delete("/clientes/<ip>")
def remove_cliente(ip):
    datos = _datos_json()
    grupo = datos.get("grupo", request.args.get("grupo", ""))
    return jsonify(clients.eliminar_cliente(grupo, ip))


@api.put("/clientes/<ip_original>")
def edit_cliente(ip_original):
    datos = _datos_json()
    resultado = clients.editar_cliente(
        datos.get("grupo", ""),
        ip_original,
        datos.get("nuevo_nombre", ""),
        datos.get("nueva_ip", ""),
    )
    return jsonify(resultado)


@api.post("/grupos")
def add_grupo():
    return jsonify(clients.agregar_grupo(_datos_json().get("nombre", "")))


@api.delete("/grupos/<nombre>")
def remove_grupo(nombre):
    return jsonify(clients.eliminar_grupo(nombre))


def _ids_clientes(datos: dict, clave: str) -> list[int] | tuple:
    ids = datos.get(clave)
    if (
        not isinstance(ids, list)
        or not ids
        or any(type(cliente_id) is not int or cliente_id <= 0 for cliente_id in ids)
    ):
        return jsonify({
            "ok": False,
            "error": f"{clave} debe ser una lista no vacía de IDs positivos",
        }), 400
    if len(set(ids)) != len(ids):
        return jsonify({"ok": False, "error": f"{clave} contiene IDs repetidos"}), 400
    return ids


@api.get("/backup/equipos")
def get_backup_equipos():
    resultado = backup_state.listar_clientes_backup()
    return (jsonify(resultado), 200) if resultado.get("ok") else (jsonify(resultado), 500)


@api.post("/backup/habilitar")
def habilitar_backup_cliente():
    datos = _datos_json()
    cliente_id = datos.get("cliente_id")
    if type(cliente_id) is not int or cliente_id <= 0:
        return jsonify({"ok": False, "error": "cliente_id debe ser un entero positivo"}), 400
    try:
        resultado = backup_state.habilitar_backup(cliente_id)
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    return (jsonify(resultado), 200) if resultado.get("ok") else (jsonify(resultado), 404)


@api.post("/backup/deshabilitar")
def deshabilitar_backup_cliente():
    cliente_id = _datos_json().get("cliente_id")
    if type(cliente_id) is not int or cliente_id <= 0:
        return jsonify({"ok": False, "error": "cliente_id debe ser un entero positivo"}), 400
    resultado = backup_state.deshabilitar_backup(cliente_id)
    if not resultado.get("ok"):
        return jsonify(resultado), 500
    if not resultado.get("actualizado"):
        return jsonify({"ok": False, "error": "El cliente no está habilitado"}), 404
    return jsonify(resultado)


@api.post("/backup/consultar")
def consultar_backup_clientes():
    datos = _datos_json()
    ids = _ids_clientes(datos, "cliente_ids")
    if isinstance(ids, tuple):
        return ids
    with ThreadPoolExecutor(max_workers=4) as executor:
        resultados = list(executor.map(backup_network.consultar_estado_backup, ids))
    return jsonify({"ok": True, "resultados": resultados})


@api.post("/backup/enviar")
def enviar_backup_clientes():
    datos = _datos_json()
    ids = _ids_clientes(datos, "cliente_ids")
    if isinstance(ids, tuple):
        return ids
    confirmar = datos.get("confirmar_desconocidos", [])
    operador = datos.get("operador", "")
    if (
        not isinstance(confirmar, list)
        or any(type(cliente_id) is not int for cliente_id in confirmar)
        or not set(confirmar).issubset(ids)
    ):
        return jsonify({
            "ok": False,
            "error": "confirmar_desconocidos debe ser un subconjunto de cliente_ids",
        }), 400
    if len(set(confirmar)) != len(confirmar):
        return jsonify({
            "ok": False,
            "error": "confirmar_desconocidos contiene IDs repetidos",
        }), 400
    if not isinstance(operador, str) or len(operador.strip()) > 120:
        return jsonify({
            "ok": False,
            "error": "El operador debe ser texto de hasta 120 caracteres",
        }), 400
    if confirmar and not operador.strip():
        return jsonify({
            "ok": False,
            "error": "Indica quién confirma los reintentos de estado desconocido",
        }), 400

    def enviar(cliente_id: int) -> dict:
        return backup_network.enviar_orden_backup(
            cliente_id,
            confirmar_desconocido=cliente_id in confirmar,
            operador=operador,
        )

    with ThreadPoolExecutor(max_workers=4) as executor:
        resultados = list(executor.map(enviar, ids))
    return jsonify({"ok": True, "resultados": resultados})


@api.get("/iconos")
def get_iconos():
    return jsonify(list(ICONOS.keys()))


@api.post("/mensajes")
def mensaje_todos():
    datos = _datos_json()
    titulo = datos.get("titulo", "")
    texto = datos.get("texto", "")
    icono = datos.get("icono", "info")
    if not titulo or not texto:
        return jsonify({
            "total": 0,
            "exitosos": 0,
            "fallidos": 0,
            "fallos": [{"ip": "local", "error": "Campos vacíos"}],
        })
    return _ejecutar_envio(
        lambda: jsonify(messaging.enviar_mensaje_todos(titulo, texto, icono))
    )


@api.post("/mensajes/cliente")
def mensaje_uno():
    datos = _datos_json()
    return _ejecutar_envio(
        lambda: jsonify(messaging.enviar_mensaje_uno(
            datos.get("ip", ""),
            datos.get("titulo", ""),
            datos.get("texto", ""),
            datos.get("icono", "info"),
        ))
    )


@api.post("/mensajes/grupo")
def mensaje_grupo():
    datos = _datos_json()
    titulo = datos.get("titulo", "")
    texto = datos.get("texto", "")
    if not titulo or not texto:
        return jsonify({
            "total": 0,
            "exitosos": 0,
            "fallidos": 0,
            "fallos": [{"ip": "local", "error": "Campos vacíos"}],
        })
    return _ejecutar_envio(
        lambda: jsonify(messaging.enviar_mensaje_grupo(
            datos.get("grupo", ""),
            titulo,
            texto,
            datos.get("icono", "info"),
        ))
    )


@api.post("/imagenes/subir")
def subir_imagen_v2():
    archivo = request.files.get("imagen")
    if archivo is None or not archivo.filename:
        return jsonify({"ok": False, "error": "No se recibió una imagen"}), 400

    try:
        datos = archivo.stream.read(image_processing.MAX_UPLOAD_BYTES + 1)
        imagen_comprimida = image_processing.preparar_imagen(datos)
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    except OSError as exc:
        return jsonify({
            "ok": False,
            "error": f"No se pudo leer la imagen subida: {exc}",
        }), 400

    image_id = uuid.uuid4().hex
    try:
        image_processing.guardar_imagen_comprimida(imagen_comprimida, image_id)
    except OSError as exc:
        return jsonify({
            "ok": False,
            "error": f"No se pudo guardar la imagen comprimida: {exc}",
        }), 500
    return jsonify({"ok": True, "image_id": image_id})


@api.post("/imagenes/enviar")
def enviar_imagen_v2():
    datos = _datos_json()
    image_id = datos.get("image_id")
    tipo = datos.get("tipo")
    destino = datos.get("destino")
    if not isinstance(image_id, str):
        return jsonify({"ok": False, "error": "Falta el identificador de imagen"}), 400
    if tipo not in ("fondo", "imagen"):
        return jsonify({
            "ok": False,
            "error": "Tipo inválido. Usa 'fondo' o 'imagen'",
        }), 400
    if destino not in ("todos", "grupo", "equipo"):
        return jsonify({
            "ok": False,
            "error": "Destino inválido. Usa 'todos', 'grupo' o 'equipo'",
        }), 400

    grupo = datos.get("grupo")
    ip = datos.get("ip")
    if destino == "grupo" and (
        not isinstance(grupo, str) or not grupo.strip()
    ):
        return jsonify({"ok": False, "error": "Indica el grupo de destino"}), 400
    if destino == "equipo":
        if not isinstance(ip, str) or not ip.strip():
            return jsonify({"ok": False, "error": "Indica la IP del equipo"}), 400
        try:
            ipaddress.IPv4Address(ip.strip())
        except ValueError:
            return jsonify({"ok": False, "error": "La IP del equipo no es válida"}), 400

    ruta_imagen = image_processing.buscar_imagen_comprimida(image_id)
    if ruta_imagen is None:
        return jsonify({
            "ok": False,
            "error": "El identificador de imagen no existe",
        }), 404

    if destino == "grupo":
        grupos = clients.obtener_grupos()
        if grupo not in grupos:
            return jsonify({
                "ok": False,
                "error": f"El grupo '{grupo}' no existe",
            }), 404

    def enviar():
        resultado = order_delivery.crear_y_entregar(
            tipo="CAMBIAR_FONDO" if tipo == "fondo" else "IMAGEN",
            payload={"tipo": tipo},
            destino_tipo=destino,
            destino_etiqueta=(
                grupo
                if destino == "grupo"
                else ip.strip() if destino == "equipo" else None
            ),
            image_id=image_id,
        )
        if destino == "equipo" and resultado["destinatarios"] == 0:
            return jsonify({
                "ok": False,
                "error": f"El equipo {ip.strip()} no está registrado",
            }), 404
        return jsonify(order_delivery.respuesta_masiva(resultado))

    return _ejecutar_envio(enviar)