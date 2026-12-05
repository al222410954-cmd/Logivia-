"""Helpers de acceso a datos."""
from ..extensions import db
from .responses import ApiError


def obtener_o_404(modelo, id_, mensaje="Registro no encontrado.", sucursal_id=None):
    obj = db.session.get(modelo, id_)
    if not obj or (sucursal_id is not None and getattr(obj, "sucursal_id", sucursal_id) != sucursal_id):
        raise ApiError(mensaje, 404)
    return obj
