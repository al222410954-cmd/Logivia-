"""Pedidos: CRUD y cambios de estado."""
from flask import Blueprint, g, request
from sqlalchemy import or_

from ..extensions import db
from ..models import ESTADOS_ACTIVOS, ESTADOS_PEDIDO, Cliente, Pedido
from ..services import pedido_service
from ..utils.consultas import obtener_o_404
from ..utils.decorators import requiere_permiso
from ..utils.responses import ok
from ..utils.tiempo import rango_dia
from ..utils.validators import Validador, get_json

bp = Blueprint("pedidos", __name__, url_prefix="/api/pedidos")


def _pedido(pid):
    return obtener_o_404(Pedido, pid, "Pedido no encontrado.", g.sucursal_id)


@bp.get("")
@requiere_permiso("operacion")
def listar():
    q = Pedido.query.filter(Pedido.sucursal_id == g.sucursal_id)
    estado = request.args.get("estado", "activos")
    if estado == "activos":
        q = q.filter(Pedido.estado.in_(ESTADOS_ACTIVOS))
    elif estado in ESTADOS_PEDIDO:
        q = q.filter(Pedido.estado == estado)
    if request.args.get("tipo") in ("delivery", "pickup"):
        q = q.filter(Pedido.tipo == request.args["tipo"])
    if request.args.get("fecha") == "hoy":
        inicio, fin = rango_dia()
        q = q.filter(Pedido.creado_en >= inicio, Pedido.creado_en < fin)
    texto = (request.args.get("q") or "").strip().lstrip("#")
    if texto:
        q = q.join(Cliente)
        filtros = [Cliente.nombre.ilike(f"%{texto}%")]
        if texto.isdigit():
            filtros.append(Pedido.numero == int(texto))
        q = q.filter(or_(*filtros))
    try:
        limite = max(1, min(int(request.args.get("limite", 100)), 500))
    except ValueError:
        limite = 100
    pedidos = q.order_by(Pedido.creado_en.desc(), Pedido.id.desc()).limit(limite).all()
    return ok([p.to_dict() for p in pedidos], total=len(pedidos))


@bp.get("/<int:pid>")
@requiere_permiso("operacion", "cocina")
def obtener(pid):
    return ok(_pedido(pid).to_dict())


@bp.post("")
@requiere_permiso("operacion")
def crear():
    pedido, sin_receta = pedido_service.crear_pedido(get_json(), g.usuario, g.sucursal_id)
    db.session.commit()
    mensaje = f"Pedido {pedido.codigo} registrado."
    if sin_receta:
        mensaje += f" Sin receta (no descuentan inventario): {', '.join(sin_receta)}."
    return ok(pedido.to_dict(), 201, mensaje)


@bp.put("/<int:pid>")
@requiere_permiso("operacion")
def actualizar(pid):
    pedido, _ = pedido_service.actualizar_pedido(_pedido(pid), get_json(), g.usuario)
    db.session.commit()
    return ok(pedido.to_dict(), mensaje=f"Pedido {pedido.codigo} actualizado.")


@bp.patch("/<int:pid>/estado")
@requiere_permiso("operacion")
def cambiar_estado(pid):
    v = Validador(get_json())
    v.opcion("estado", ESTADOS_PEDIDO, requerido=True).texto("motivo", max_len=255)
    datos = v.validar()
    pedido = pedido_service.cambiar_estado(_pedido(pid), datos["estado"], g.usuario, datos.get("motivo"))
    db.session.commit()
    return ok(pedido.to_dict(), mensaje=f"Pedido {pedido.codigo}: {pedido.to_dict(False)['estado_etiqueta']}.")
