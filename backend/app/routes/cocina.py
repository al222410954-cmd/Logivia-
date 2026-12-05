"""Pantalla de cocina (Kanban)."""
from datetime import timedelta

from flask import Blueprint, g

from ..extensions import db
from ..models import ESTADOS_PEDIDO, Pedido
from ..services import pedido_service
from ..utils.consultas import obtener_o_404
from ..utils.decorators import requiere_permiso
from ..utils.responses import ApiError, ok
from ..utils.tiempo import ahora
from ..utils.validators import Validador, get_json

bp = Blueprint("cocina", __name__, url_prefix="/api/cocina")

ESTADOS_COCINA = ("por_preparar", "en_cocina", "listo")


@bp.get("/pedidos")
@requiere_permiso("cocina")
def pedidos():
    activos = (Pedido.query
               .filter(Pedido.sucursal_id == g.sucursal_id, Pedido.estado.in_(ESTADOS_COCINA))
               .order_by(Pedido.creado_en.asc(), Pedido.id.asc()).all())
    columnas = {e: [] for e in ESTADOS_COCINA}
    for p in activos:
        columnas[p.estado].append(p.to_dict())

    hace_una_hora = ahora() - timedelta(hours=1)
    despachados = Pedido.query.filter(
        Pedido.sucursal_id == g.sucursal_id, Pedido.estado == "entregado", Pedido.fecha_entregado >= hace_una_hora
    ).count()
    return ok({
        "columnas": columnas,
        "resumen": {
            "por_preparar": len(columnas["por_preparar"]),
            "en_cocina": len(columnas["en_cocina"]),
            "listo": len(columnas["listo"]),
            "atrasados": sum(1 for p in activos if p.atrasado and p.estado != "listo"),
            "despachados_ultima_hora": despachados,
        },
        "servidor_ahora": ahora().isoformat(),
    })


@bp.patch("/pedidos/<int:pid>/estado")
@requiere_permiso("cocina")
def cambiar_estado(pid):
    """Avanza el pedido al siguiente estado o al indicado en {"estado": ...}."""
    pedido = obtener_o_404(Pedido, pid, "Pedido no encontrado.", g.sucursal_id)
    data = get_json()
    if data.get("estado"):
        nuevo = Validador(data).opcion("estado", ESTADOS_PEDIDO, requerido=True).validar()["estado"]
        if nuevo == "cancelado" and not g.usuario.tiene_permiso("operacion"):
            raise ApiError("Solo el personal de operación puede cancelar pedidos.", 403)
    else:
        nuevo = pedido_service.siguiente_estado_cocina(pedido)
    pedido_service.cambiar_estado(pedido, nuevo, g.usuario, data.get("motivo"))
    db.session.commit()
    return ok(pedido.to_dict(), mensaje=f"{pedido.codigo} → {pedido.to_dict(False)['estado_etiqueta']}")
