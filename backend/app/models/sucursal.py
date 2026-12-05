from ..extensions import db
from .base import TimestampMixin


class Sucursal(TimestampMixin, db.Model):
    __tablename__ = "sucursales"

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(120), nullable=False, unique=True)
    direccion = db.Column(db.String(255), nullable=True)
    telefono = db.Column(db.String(30), nullable=True)
    activa = db.Column(db.Boolean, nullable=False, default=True)

    usuarios = db.relationship("Usuario", back_populates="sucursal")

    def to_dict(self):
        return {
            "id": self.id,
            "nombre": self.nombre,
            "direccion": self.direccion,
            "telefono": self.telefono,
            "activa": self.activa,
            **self._timestamps(),
        }
