"""Gestión de usuarios (solo administradores)."""
from flask import Blueprint, g, request
from sqlalchemy import func, or_

from ..extensions import db
from ..models import PERMISOS_DISPONIBLES, ROLES, Sucursal, Usuario
from ..utils.consultas import obtener_o_404
from ..utils.decorators import solo_admin
from ..utils.responses import ApiError, ok
from ..utils.validators import Validador, get_json

bp = Blueprint("usuarios", __name__, url_prefix="/api/usuarios")


def _validar(data, parcial=False):
    v = Validador(data, parcial=parcial)
    v.texto("nombre", requerido=True, max_len=120, min_len=2)
    v.texto("usuario", requerido=True, max_len=60, min_len=3)
    v.email("email", requerido=True)
    v.opcion("rol", ROLES, requerido=True)
    v.texto("password", requerido=not parcial, min_len=8, max_len=128)
    v.entero("sucursal_id", minimo=1).lista("permisos").booleano("activo")
    datos = v.validar()
    if "permisos" in datos:
        invalidos = [p for p in datos["permisos"] if p not in PERMISOS_DISPONIBLES]
        if invalidos:
            raise ApiError("Permisos no válidos.", 422, {"permisos": ", ".join(map(str, invalidos))})
    if datos.get("sucursal_id") and not db.session.get(Sucursal, datos["sucursal_id"]):
        raise ApiError("La sucursal no existe.", 422, {"sucursal_id": "No existe."})
    return datos


def _verificar_unicos(datos, excluir_id=None):
    filtros = []
    if datos.get("email"):
        filtros.append(func.lower(Usuario.email) == datos["email"].lower())
    if datos.get("usuario"):
        filtros.append(func.lower(Usuario.usuario) == datos["usuario"].lower())
    if not filtros:
        return
    q = Usuario.query.filter(or_(*filtros))
    if excluir_id:
        q = q.filter(Usuario.id != excluir_id)
    existente = q.first()
    if existente:
        campo = "email" if datos.get("email") and existente.email.lower() == datos["email"].lower() else "usuario"
        raise ApiError("Ya existe un usuario con esos datos.", 409, {campo: "Ya está registrado."})


@bp.get("")
@solo_admin
def listar():
    q = Usuario.query
    texto = (request.args.get("q") or "").strip()
    if texto:
        like = f"%{texto}%"
        q = q.filter(or_(Usuario.nombre.ilike(like), Usuario.email.ilike(like), Usuario.usuario.ilike(like)))
    return ok([u.to_dict() for u in q.order_by(Usuario.nombre).all()])


@bp.get("/permisos")
@solo_admin
def permisos():
    return ok([{"clave": k, "descripcion": v} for k, v in PERMISOS_DISPONIBLES.items()])


@bp.get("/<int:usuario_id>")
@solo_admin
def obtener(usuario_id):
    return ok(obtener_o_404(Usuario, usuario_id, "Usuario no encontrado.").to_dict())


@bp.post("")
@solo_admin
def crear():
    datos = _validar(get_json())
    _verificar_unicos(datos)
    usuario = Usuario(
        nombre=datos["nombre"], usuario=datos["usuario"], email=datos["email"], rol=datos["rol"],
        sucursal_id=datos.get("sucursal_id"), activo=datos.get("activo", True),
    )
    usuario.permisos = datos.get("permisos", [])
    usuario.set_password(datos["password"])
    db.session.add(usuario)
    db.session.commit()
    return ok(usuario.to_dict(), 201, "Usuario creado.")


@bp.put("/<int:usuario_id>")
@solo_admin
def actualizar(usuario_id):
    usuario = db.session.get(Usuario, usuario_id)
    if not usuario:
        raise ApiError("Usuario no encontrado.", 404)
    datos = _validar(get_json(), parcial=True)
    _verificar_unicos(datos, excluir_id=usuario.id)

    if usuario.id == g.usuario.id and (datos.get("rol") == "empleado" or datos.get("activo") is False):
        raise ApiError("No puedes quitarte el rol de administrador ni desactivar tu propia cuenta.", 409)
    if usuario.es_admin and (datos.get("rol") == "empleado" or datos.get("activo") is False):
        if Usuario.query.filter_by(rol="admin", activo=True).count() <= 1:
            raise ApiError("Debe existir al menos un administrador activo.", 409)

    for campo in ("nombre", "usuario", "email", "rol", "sucursal_id", "activo"):
        if campo in datos:
            setattr(usuario, campo, datos[campo])
    if "permisos" in datos:
        usuario.permisos = datos["permisos"]
    if datos.get("password"):
        usuario.set_password(datos["password"])
    db.session.commit()
    return ok(usuario.to_dict(), mensaje="Usuario actualizado.")


@bp.delete("/<int:usuario_id>")
@solo_admin
def eliminar(usuario_id):
    usuario = db.session.get(Usuario, usuario_id)
    if not usuario:
        raise ApiError("Usuario no encontrado.", 404)
    if usuario.id == g.usuario.id:
        raise ApiError("No puedes eliminar tu propia cuenta.", 409)
    if usuario.es_admin and Usuario.query.filter_by(rol="admin", activo=True).count() <= 1:
        raise ApiError("Debe existir al menos un administrador activo.", 409)
    db.session.delete(usuario)
    db.session.commit()
    return ok(mensaje="Usuario eliminado.")
