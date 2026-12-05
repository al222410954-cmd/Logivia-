from ..extensions import db
from .base import TimestampMixin


class Cliente(TimestampMixin, db.Model):
    __tablename__ = "clientes"

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(120), nullable=False)
    telefono = db.Column(db.String(30), nullable=True)
    email = db.Column(db.String(160), nullable=True)
    direccion = db.Column(db.String(255), nullable=True)

    pedidos = db.relationship("Pedido", back_populates="cliente")

    __table_args__ = (
        db.UniqueConstraint("nombre", "telefono", name="uq_clientes_nombre_telefono"),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "nombre": self.nombre,
            "telefono": self.telefono,
            "email": self.email,
            "direccion": self.direccion,
            **self._timestamps(),
        }
