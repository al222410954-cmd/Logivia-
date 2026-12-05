"""Protección de rutas: autenticación JWT + control de permisos por rol."""
from functools import wraps

from flask import g
from flask_jwt_extended import get_jwt, get_jwt_identity, verify_jwt_in_request

from ..extensions import db
from ..models import Sucursal, Usuario
from .responses import ApiError


def _cargar_contexto():
    verify_jwt_in_request()
    usuario = db.session.get(Usuario, int(get_jwt_identity()))
    if not usuario or not usuario.activo:
        raise ApiError("Tu cuenta no está activa. Inicia sesión nuevamente.", 401)
    claims = get_jwt()
    sucursal_id = claims.get("sucursal_id")
    sucursal = db.session.get(Sucursal, sucursal_id) if sucursal_id else None
    if not sucursal or not sucursal.activa or not usuario.puede_acceder_sucursal(sucursal.id):
        raise ApiError("La sucursal de la sesión no es válida.", 401)
    g.usuario = usuario
    g.sucursal = sucursal
    g.sucursal_id = sucursal.id


def login_requerido(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        _cargar_contexto()
        return fn(*args, **kwargs)

    return wrapper


def requiere_permiso(*permisos):
    """El usuario debe tener al menos uno de los permisos indicados (admin siempre pasa)."""

    def decorador(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            _cargar_contexto()
            if not any(g.usuario.tiene_permiso(p) for p in permisos):
                raise ApiError("No tienes permisos para realizar esta acción.", 403)
            return fn(*args, **kwargs)

        return wrapper

    return decorador


def solo_admin(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        _cargar_contexto()
        if not g.usuario.es_admin:
            raise ApiError("Acción reservada para administradores.", 403)
        return fn(*args, **kwargs)

    return wrapper
