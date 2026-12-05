"""Autenticación: login, logout, sesión actual y recuperación de contraseña."""
import time
from collections import defaultdict, deque
from datetime import datetime, timezone

from flask import Blueprint, current_app, g, request
from flask_jwt_extended import create_access_token, get_jwt
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy import func, or_

from ..extensions import db
from ..models import Sucursal, TokenRevocado, Usuario
from ..utils.decorators import login_requerido
from ..utils.responses import ApiError, ok
from ..utils.tiempo import ahora
from ..utils.validators import Validador, get_json

bp = Blueprint("auth", __name__, url_prefix="/api/auth")

# Limitador sencillo en memoria contra fuerza bruta: 5 fallos en 5 minutos.
_FALLOS: dict[str, deque] = defaultdict(deque)
MAX_FALLOS, VENTANA_SEG = 5, 300


def _clave_intentos(identificador: str) -> str:
    return f"{request.remote_addr}|{identificador.lower()}"


def _verificar_bloqueo(clave):
    ahora_ts = time.time()
    intentos = _FALLOS[clave]
    while intentos and ahora_ts - intentos[0] > VENTANA_SEG:
        intentos.popleft()
    if len(intentos) >= MAX_FALLOS:
        espera = int(VENTANA_SEG - (ahora_ts - intentos[0])) // 60 + 1
        raise ApiError(f"Demasiados intentos fallidos. Intenta de nuevo en {espera} min.", 429)


def _emitir_token(usuario: Usuario, sucursal: Sucursal) -> str:
    return create_access_token(
        identity=str(usuario.id),
        additional_claims={"rol": usuario.rol, "sucursal_id": sucursal.id, "nombre": usuario.nombre},
    )


def _sesion(usuario, sucursal, token=None):
    data = {"usuario": usuario.to_dict(), "sucursal": sucursal.to_dict()}
    if token:
        data["token"] = token
        data["expira_en_seg"] = int(current_app.config["JWT_ACCESS_TOKEN_EXPIRES"].total_seconds())
    return data


@bp.get("/sucursales")
def sucursales_publicas():
    """Lista mínima de sucursales activas para el selector del login."""
    sucursales = Sucursal.query.filter_by(activa=True).order_by(Sucursal.nombre).all()
    return ok([{"id": s.id, "nombre": s.nombre} for s in sucursales])


@bp.post("/login")
def login():
    data = get_json()
    v = Validador(data)
    v.texto("usuario", requerido=True, max_len=160).texto("password", requerido=True, max_len=128)
    v.entero("sucursal_id", requerido=True, minimo=1)
    datos = v.validar()

    clave = _clave_intentos(datos["usuario"])
    _verificar_bloqueo(clave)

    ident = datos["usuario"].lower()
    usuario = Usuario.query.filter(
        or_(func.lower(Usuario.email) == ident, func.lower(Usuario.usuario) == ident)
    ).first()
    if not usuario or not usuario.check_password(datos["password"]):
        _FALLOS[clave].append(time.time())
        raise ApiError("Usuario o contraseña incorrectos.", 401)
    if not usuario.activo:
        raise ApiError("Tu cuenta está desactivada. Contacta al administrador.", 403)

    sucursal = db.session.get(Sucursal, datos["sucursal_id"])
    if not sucursal or not sucursal.activa:
        raise ApiError("La sucursal seleccionada no está disponible.", 422, {"sucursal_id": "Sucursal no válida."})
    if not usuario.puede_acceder_sucursal(sucursal.id):
        raise ApiError("No tienes acceso a la sucursal seleccionada.", 403, {"sucursal_id": "Sin acceso."})

    _FALLOS.pop(clave, None)
    usuario.ultimo_acceso = ahora()
    db.session.commit()
    return ok(_sesion(usuario, sucursal, _emitir_token(usuario, sucursal)), mensaje="Bienvenido a LOGIVIA")


@bp.post("/logout")
@login_requerido
def logout():
    jwt_data = get_jwt()
    expira = datetime.fromtimestamp(jwt_data["exp"], tz=timezone.utc).replace(tzinfo=None)
    if not TokenRevocado.query.filter_by(jti=jwt_data["jti"]).first():
        db.session.add(TokenRevocado(jti=jwt_data["jti"], expira_en=expira))
    # Limpieza de tokens expirados
    TokenRevocado.query.filter(TokenRevocado.expira_en < datetime.utcnow()).delete()
    db.session.commit()
    return ok(mensaje="Sesión cerrada correctamente.")


@bp.get("/me")
@login_requerido
def me():
    return ok(_sesion(g.usuario, g.sucursal))


@bp.post("/cambiar-sucursal")
@login_requerido
def cambiar_sucursal():
    datos = Validador(get_json()).entero("sucursal_id", requerido=True, minimo=1).validar()
    sucursal = db.session.get(Sucursal, datos["sucursal_id"])
    if not sucursal or not sucursal.activa or not g.usuario.puede_acceder_sucursal(sucursal.id):
        raise ApiError("No tienes acceso a esa sucursal.", 403)
    return ok(_sesion(g.usuario, sucursal, _emitir_token(g.usuario, sucursal)), mensaje=f"Sucursal: {sucursal.nombre}")


@bp.put("/password")
@login_requerido
def cambiar_password():
    v = Validador(get_json())
    v.texto("password_actual", requerido=True, max_len=128).texto("password_nueva", requerido=True, min_len=8, max_len=128)
    datos = v.validar()
    if not g.usuario.check_password(datos["password_actual"]):
        raise ApiError("La contraseña actual no es correcta.", 422, {"password_actual": "Incorrecta."})
    g.usuario.set_password(datos["password_nueva"])
    db.session.commit()
    return ok(mensaje="Contraseña actualizada.")


# --- Recuperación de contraseña -------------------------------------------
def _serializer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="logivia-reset")


@bp.post("/recuperar")
def recuperar():
    """Genera un enlace de restablecimiento (válido 30 min).

    Al no depender de servicios de pago, el enlace se escribe en la consola del
    servidor. Para producción basta con sustituir el `logger.warning` por el
    envío de correo (SMTP).
    """
    datos = Validador(get_json()).email("email", requerido=True).validar()
    usuario = Usuario.query.filter(func.lower(Usuario.email) == datos["email"]).first()
    if usuario and usuario.activo:
        token = _serializer().dumps({"uid": usuario.id, "h": usuario.password_hash[-12:]})
        enlace = f"{request.host_url}login.html?reset={token}"
        current_app.logger.warning("[LOGIVIA] Enlace de recuperación para %s: %s", usuario.email, enlace)
    # Respuesta idéntica exista o no el correo (evita enumeración de usuarios).
    return ok(mensaje="Si el correo está registrado, recibirás las instrucciones para restablecer tu contraseña.")


@bp.post("/restablecer")
def restablecer():
    v = Validador(get_json())
    v.texto("token", requerido=True, max_len=500).texto("password", requerido=True, min_len=8, max_len=128)
    datos = v.validar()
    try:
        payload = _serializer().loads(datos["token"], max_age=1800)
    except SignatureExpired:
        raise ApiError("El enlace de recuperación expiró. Solicita uno nuevo.", 400)
    except BadSignature:
        raise ApiError("El enlace de recuperación no es válido.", 400)
    usuario = db.session.get(Usuario, payload.get("uid"))
    # El hash parcial invalida el enlace en cuanto la contraseña cambia (uso único).
    if not usuario or usuario.password_hash[-12:] != payload.get("h"):
        raise ApiError("El enlace de recuperación ya fue utilizado.", 400)
    usuario.set_password(datos["password"])
    db.session.commit()
    return ok(mensaje="Contraseña restablecida. Ya puedes iniciar sesión.")
