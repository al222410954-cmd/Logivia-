"""Fábrica de la aplicación Flask de LOGIVIA."""
import logging
import os
import warnings
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, abort, request, send_from_directory
from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError, SAWarning
from werkzeug.exceptions import HTTPException

from .config import CONFIGS, PROJECT_DIR, BACKEND_DIR

# Variables de entorno: primero backend/.env y luego .env de la raíz.
load_dotenv(BACKEND_DIR / ".env")
load_dotenv(PROJECT_DIR / ".env")

from .extensions import cors, db, jwt  # noqa: E402
from .utils.responses import ApiError, error  # noqa: E402

# SQLite almacena Numeric como REAL; el aviso no aplica a PostgreSQL/MySQL.
warnings.filterwarnings("ignore", category=SAWarning, message=".*Decimal objects natively.*")


@event.listens_for(Engine, "connect")
def _sqlite_pragmas(dbapi_connection, connection_record):
    """Activa claves foráneas y WAL en SQLite (ignorado por otros motores)."""
    if dbapi_connection.__class__.__module__.startswith("sqlite3"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()


def create_app(config_name: str | None = None) -> Flask:
    config_name = config_name or os.getenv("FLASK_ENV", "development")
    app = Flask(__name__, static_folder=None)
    app.config.from_object(CONFIGS.get(config_name, CONFIGS["development"]))
    app.json.sort_keys = False
    app.json.ensure_ascii = False

    uri = app.config["SQLALCHEMY_DATABASE_URI"]
    if uri.startswith("sqlite:///") and ":memory:" not in uri:
        Path(uri.replace("sqlite:///", "")).parent.mkdir(parents=True, exist_ok=True)

    db.init_app(app)
    jwt.init_app(app)
    cors.init_app(app, resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}},
                  supports_credentials=False, allow_headers=["Content-Type", "Authorization"])

    from . import models  # noqa: F401  (registra los modelos)
    from .routes import BLUEPRINTS
    for bp in BLUEPRINTS:
        app.register_blueprint(bp)

    _registrar_jwt_callbacks()
    _registrar_errores(app)
    _registrar_cli(app)
    _registrar_frontend(app)
    _cabeceras_seguridad(app)

    @app.get("/api/salud")
    def salud():
        return {"ok": True, "servicio": "LOGIVIA API", "estado": "operativo"}

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    return app


def _registrar_jwt_callbacks():
    from .models import TokenRevocado

    @jwt.token_in_blocklist_loader
    def _revocado(jwt_header, jwt_payload):
        return db.session.query(TokenRevocado.id).filter_by(jti=jwt_payload["jti"]).scalar() is not None

    @jwt.expired_token_loader
    def _expirado(jwt_header, jwt_payload):
        return error("Tu sesión expiró. Inicia sesión nuevamente.", 401)

    @jwt.revoked_token_loader
    def _revocado_resp(jwt_header, jwt_payload):
        return error("La sesión fue cerrada. Inicia sesión nuevamente.", 401)

    @jwt.invalid_token_loader
    def _invalido(motivo):
        return error("Token de sesión no válido.", 401)

    @jwt.unauthorized_loader
    def _sin_token(motivo):
        return error("Debes iniciar sesión para acceder.", 401)


def _registrar_errores(app):
    @app.errorhandler(ApiError)
    def _api_error(e: ApiError):
        db.session.rollback()
        return error(e.mensaje, e.status, e.errores)

    @app.errorhandler(IntegrityError)
    def _integridad(e):
        db.session.rollback()
        app.logger.warning("IntegrityError: %s", e.orig)
        return error("La operación viola una regla de integridad (duplicado, valor negativo o referencia inválida).", 409)

    @app.errorhandler(HTTPException)
    def _http(e: HTTPException):
        if request.path.startswith("/api/"):
            mensajes = {404: "Recurso no encontrado.", 405: "Método no permitido.", 400: "Petición no válida."}
            return error(mensajes.get(e.code, e.description), e.code)
        return e

    @app.errorhandler(Exception)
    def _inesperado(e):
        db.session.rollback()
        app.logger.exception("Error no controlado")
        return error("Ocurrió un error interno. Intenta de nuevo.", 500)


def _registrar_cli(app):
    @app.cli.command("init-db")
    def init_db_cmd():
        """Crea las tablas y carga datos de demostración (si la BD está vacía)."""
        from .seed import sembrar
        sembrar(reset=False)

    @app.cli.command("reset-db")
    def reset_db_cmd():
        """Elimina y vuelve a crear la base con datos de demostración."""
        from .seed import sembrar
        sembrar(reset=True)


def _registrar_frontend(app):
    if not app.config["SERVE_FRONTEND"]:
        return
    frontend = Path(app.config["FRONTEND_DIR"])

    @app.get("/")
    def _index():
        return send_from_directory(frontend, "index.html")

    @app.get("/<path:ruta>")
    def _estaticos(ruta):
        if ruta.startswith("api/"):
            abort(404)
        destino = (frontend / ruta).resolve()
        if not str(destino).startswith(str(frontend.resolve())) or not destino.is_file():
            abort(404)
        respuesta = send_from_directory(frontend, ruta)
        if ruta.endswith((".html", ".js", ".css")):
            respuesta.headers["Cache-Control"] = "no-cache"
        return respuesta


def _cabeceras_seguridad(app):
    @app.after_request
    def _headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        resp.headers.setdefault("Referrer-Policy", "same-origin")
        if request.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        return resp
