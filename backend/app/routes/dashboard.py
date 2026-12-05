"""Indicadores del panel de operación."""
from flask import Blueprint, g

from ..services import dashboard_service
from ..utils.decorators import requiere_permiso
from ..utils.responses import ok

bp = Blueprint("dashboard", __name__, url_prefix="/api/dashboard")


@bp.get("/estadisticas")
@requiere_permiso("operacion")
def estadisticas():
    return ok(dashboard_service.estadisticas(g.sucursal_id))


@bp.get("/alertas")
@requiere_permiso("operacion", "inventario")
def alertas():
    return ok(dashboard_service.alertas(g.sucursal_id))
