"""Respuestas JSON homogéneas y excepción de API."""
from flask import jsonify


class ApiError(Exception):
    """Error controlado que se transforma en una respuesta JSON."""

    def __init__(self, mensaje: str, status: int = 400, errores: dict | None = None):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.status = status
        self.errores = errores or {}


def ok(data=None, status: int = 200, mensaje: str | None = None, **extra):
    body = {"ok": True}
    if mensaje:
        body["mensaje"] = mensaje
    if data is not None:
        body["data"] = data
    body.update(extra)
    return jsonify(body), status


def error(mensaje: str, status: int = 400, errores: dict | None = None):
    body = {"ok": False, "error": mensaje}
    if errores:
        body["errores"] = errores
    return jsonify(body), status
