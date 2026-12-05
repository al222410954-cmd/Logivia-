"""Lógica de negocio de pedidos: creación, edición y flujo de estados."""
from decimal import Decimal

from flask import current_app
from sqlalchemy import func

from ..extensions import db
from ..models import (
    ETIQUETAS_ESTADO,
    TIPOS_PEDIDO,
    TRANSICIONES,
    Cliente,
    DetallePedido,
    Pedido,
    Producto,
)
from ..utils.responses import ApiError
from ..utils.tiempo import ahora
from ..utils.validators import Validador
from . import inventario_service


def siguiente_numero() -> int:
    actual = db.session.query(func.max(Pedido.numero)).scalar()
    return (actual or 1000) + 1


def _resolver_cliente(data: dict) -> Cliente:
    if data.get("cliente_id"):
        cliente = db.session.get(Cliente, int(data["cliente_id"]))
        if not cliente:
            raise ApiError("El cliente indicado no existe.", 404)
        return cliente

    info = data.get("cliente") or {}
    if isinstance(info, str):
        info = {"nombre": info}
    v = Validador(info)
    v.texto("nombre", requerido=True, max_len=120, min_len=2).texto("telefono", max_len=30)
    v.email("email").texto("direccion", max_len=255)
    try:
        datos = v.validar()
    except ApiError as e:
        raise ApiError("Revisa los datos del cliente.", 422, {f"cliente.{k}": m for k, m in e.errores.items()})

    cliente = Cliente.query.filter_by(nombre=datos["nombre"], telefono=datos.get("telefono")).first()
    if not cliente:
        cliente = Cliente(**{k: v for k, v in datos.items() if v is not None})
        db.session.add(cliente)
        db.session.flush()
    elif datos.get("direccion"):
        cliente.direccion = datos["direccion"]
    return cliente


def _construir_detalles(items) -> list[DetallePedido]:
    if not isinstance(items, list) or not items:
        raise ApiError("El pedido debe incluir al menos un producto.", 422, {"items": "Agrega productos al pedido."})

    agrupados: dict[int, dict] = {}
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            raise ApiError("Formato de producto no válido.", 422)
        v = Validador(item)
        v.entero("producto_id", requerido=True, minimo=1).entero("cantidad", requerido=True, minimo=1, maximo=500)
        v.texto("notas", max_len=255)
        try:
            d = v.validar()
        except ApiError as e:
            raise ApiError(f"Producto #{idx + 1}: revisa los datos.", 422, e.errores)
        prev = agrupados.get(d["producto_id"])
        if prev:
            prev["cantidad"] += d["cantidad"]
            if d.get("notas"):
                prev["notas"] = "; ".join(filter(None, [prev.get("notas"), d["notas"]]))[:255]
        else:
            agrupados[d["producto_id"]] = d

    detalles = []
    for producto_id, d in agrupados.items():
        producto = db.session.get(Producto, producto_id)
        if not producto or not producto.activo:
            raise ApiError(f"El producto {producto_id} no existe o no está disponible.", 422)
        precio = Decimal(str(producto.precio))
        detalles.append(DetallePedido(
            producto_id=producto.id,
            producto=producto,
            cantidad=d["cantidad"],
            precio_unitario=precio,
            subtotal=precio * d["cantidad"],
            notas=d.get("notas"),
        ))
    return detalles


def _tiempo_estimado(detalles, tipo) -> int:
    base = max((d.producto.tiempo_preparacion_min for d in detalles if d.producto), default=0)
    extra = 10 if tipo == "delivery" else 5
    return max(base + extra, 10) if base else current_app.config["TIEMPO_ESTIMADO_DEFAULT_MIN"]


def _validar_cabecera(data, parcial=False):
    v = Validador(data, parcial=parcial)
    v.opcion("tipo", TIPOS_PEDIDO, requerido=True).texto("notas", max_len=500)
    v.texto("direccion_entrega", max_len=255).entero("tiempo_estimado_min", minimo=5, maximo=240)
    datos = v.validar()
    return datos


def crear_pedido(data: dict, usuario, sucursal_id: int) -> tuple[Pedido, list]:
    datos = _validar_cabecera(data)
    cliente = _resolver_cliente(data)
    detalles = _construir_detalles(data.get("items"))

    pedido = Pedido(
        numero=siguiente_numero(),
        sucursal_id=sucursal_id,
        cliente=cliente,
        usuario_id=usuario.id,
        tipo=datos["tipo"],
        estado="por_preparar",
        notas=datos.get("notas"),
        direccion_entrega=datos.get("direccion_entrega") or (cliente.direccion if datos["tipo"] == "delivery" else None),
        detalles=detalles,
    )
    pedido.recalcular_total()
    pedido.tiempo_estimado_min = datos.get("tiempo_estimado_min") or _tiempo_estimado(detalles, pedido.tipo)
    db.session.add(pedido)
    db.session.flush()

    _, sin_receta = inventario_service.descontar_pedido(pedido, usuario.id)
    return pedido, sin_receta


def actualizar_pedido(pedido: Pedido, data: dict, usuario) -> tuple[Pedido, list]:
    if not pedido.editable:
        raise ApiError("Solo se pueden editar pedidos que aún no entran a cocina.", 409)

    datos = _validar_cabecera(data, parcial=True)
    for campo in ("tipo", "notas", "direccion_entrega", "tiempo_estimado_min"):
        if campo in datos:
            setattr(pedido, campo, datos[campo])

    if data.get("cliente_id") or data.get("cliente"):
        pedido.cliente = _resolver_cliente(data)

    sin_receta = []
    if "items" in data:
        nuevos = _construir_detalles(data["items"])
        # Devuelve lo descontado, reemplaza las líneas y vuelve a descontar.
        inventario_service.revertir_pedido(pedido, usuario.id, f"Edición pedido {pedido.codigo}")
        pedido.detalles.clear()
        db.session.flush()
        for det in nuevos:
            pedido.detalles.append(det)
        pedido.recalcular_total()
        if "tiempo_estimado_min" not in datos:
            pedido.tiempo_estimado_min = _tiempo_estimado(nuevos, pedido.tipo)
        db.session.flush()
        _, sin_receta = inventario_service.descontar_pedido(pedido, usuario.id)
    return pedido, sin_receta


def cambiar_estado(pedido: Pedido, nuevo_estado: str, usuario, motivo: str | None = None) -> Pedido:
    if nuevo_estado not in ETIQUETAS_ESTADO:
        raise ApiError("Estado no válido.", 422, {"estado": "Estado desconocido."})
    if nuevo_estado == pedido.estado:
        return pedido
    if nuevo_estado not in TRANSICIONES.get(pedido.estado, ()):
        raise ApiError(
            f"No se puede pasar de «{ETIQUETAS_ESTADO[pedido.estado]}» a «{ETIQUETAS_ESTADO[nuevo_estado]}».", 409
        )

    momento = ahora()
    anterior = pedido.estado
    if nuevo_estado == "en_cocina":
        pedido.fecha_inicio_cocina = pedido.fecha_inicio_cocina or momento
        pedido.fecha_listo = None
    elif nuevo_estado == "listo":
        pedido.fecha_listo = momento
    elif nuevo_estado == "entregado":
        pedido.fecha_entregado = momento
    elif nuevo_estado == "por_preparar":
        pedido.fecha_inicio_cocina = None
    elif nuevo_estado == "cancelado":
        pedido.fecha_cancelado = momento
        pedido.motivo_cancelacion = (motivo or "Cancelado por el usuario")[:255]
        # Si aún no se preparó, los insumos regresan al inventario.
        # Si ya estaba en cocina o listo, se consideran consumidos (merma).
        if anterior == "por_preparar":
            inventario_service.revertir_pedido(pedido, usuario.id, f"Cancelación pedido {pedido.codigo}")

    pedido.estado = nuevo_estado
    return pedido


def siguiente_estado_cocina(pedido: Pedido) -> str:
    flujo = {"por_preparar": "en_cocina", "en_cocina": "listo", "listo": "entregado"}
    if pedido.estado not in flujo:
        raise ApiError("Este pedido ya no está en el flujo de cocina.", 409)
    return flujo[pedido.estado]
