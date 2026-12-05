"""Validación de datos de entrada (lado servidor).

Cada función acumula errores en un diccionario para devolver todos los
problemas de un formulario en una sola respuesta 422.
"""
import re
from decimal import Decimal, InvalidOperation

from flask import request

from .responses import ApiError

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def get_json() -> dict:
    data = request.get_json(silent=True)
    if data is None:
        if request.data:
            raise ApiError("El cuerpo de la petición no es JSON válido.", 400)
        return {}
    if not isinstance(data, dict):
        raise ApiError("Se esperaba un objeto JSON.", 400)
    return data


class Validador:
    def __init__(self, data: dict, parcial: bool = False):
        self.data = data or {}
        self.parcial = parcial  # en PUT parciales solo se validan los campos presentes
        self.errores: dict[str, str] = {}
        self.limpio: dict = {}

    def _presente(self, campo):
        return campo in self.data and self.data[campo] is not None and str(self.data[campo]).strip() != ""

    def _falta(self, campo, requerido):
        if self._presente(campo):
            return False
        if requerido and not self.parcial:
            self.errores[campo] = "Este campo es obligatorio."
        elif campo in self.data:
            self.limpio[campo] = None
        return True

    def texto(self, campo, requerido=False, max_len=255, min_len=1):
        if self._falta(campo, requerido):
            return self
        valor = str(self.data[campo]).strip()
        if len(valor) < min_len:
            self.errores[campo] = f"Debe tener al menos {min_len} caracteres."
        elif len(valor) > max_len:
            self.errores[campo] = f"No debe superar {max_len} caracteres."
        else:
            self.limpio[campo] = valor
        return self

    def email(self, campo, requerido=False):
        if self._falta(campo, requerido):
            return self
        valor = str(self.data[campo]).strip().lower()
        if not EMAIL_RE.match(valor) or len(valor) > 160:
            self.errores[campo] = "Correo electrónico no válido."
        else:
            self.limpio[campo] = valor
        return self

    def decimal(self, campo, requerido=False, minimo=0, permitir_cero=True, maximo=10_000_000):
        if self._falta(campo, requerido):
            return self
        try:
            valor = Decimal(str(self.data[campo]))
            if not valor.is_finite():
                raise InvalidOperation
        except (InvalidOperation, ValueError):
            self.errores[campo] = "Debe ser un número."
            return self
        if valor < minimo or (not permitir_cero and valor == 0):
            self.errores[campo] = "Debe ser mayor que cero." if not permitir_cero else f"No puede ser menor que {minimo}."
        elif valor > maximo:
            self.errores[campo] = "El valor es demasiado grande."
        else:
            self.limpio[campo] = valor
        return self

    def entero(self, campo, requerido=False, minimo=None, maximo=None):
        if self._falta(campo, requerido):
            return self
        try:
            valor = int(str(self.data[campo]))
        except ValueError:
            self.errores[campo] = "Debe ser un número entero."
            return self
        if minimo is not None and valor < minimo:
            self.errores[campo] = f"Debe ser mayor o igual a {minimo}."
        elif maximo is not None and valor > maximo:
            self.errores[campo] = f"Debe ser menor o igual a {maximo}."
        else:
            self.limpio[campo] = valor
        return self

    def opcion(self, campo, opciones, requerido=False):
        if self._falta(campo, requerido):
            return self
        valor = str(self.data[campo]).strip()
        if valor not in opciones:
            self.errores[campo] = f"Valor no permitido. Opciones: {', '.join(opciones)}."
        else:
            self.limpio[campo] = valor
        return self

    def booleano(self, campo):
        if campo in self.data and self.data[campo] is not None:
            v = self.data[campo]
            self.limpio[campo] = v if isinstance(v, bool) else str(v).lower() in {"1", "true", "si", "sí", "on"}
        return self

    def lista(self, campo, requerido=False):
        if campo not in self.data:
            if requerido and not self.parcial:
                self.errores[campo] = "Este campo es obligatorio."
            return self
        if not isinstance(self.data[campo], list):
            self.errores[campo] = "Debe ser una lista."
        else:
            self.limpio[campo] = self.data[campo]
        return self

    def validar(self) -> dict:
        if self.errores:
            raise ApiError("Revisa los datos del formulario.", 422, self.errores)
        return self.limpio
