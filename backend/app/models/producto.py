from ..extensions import db
from .base import TimestampMixin

TIPOS_CATEGORIA = ("producto", "insumo")


class Categoria(TimestampMixin, db.Model):
    """Categorías para productos del menú y para insumos."""

    __tablename__ = "categorias"

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(80), nullable=False)
    tipo = db.Column(db.String(20), nullable=False, default="insumo")
    descripcion = db.Column(db.String(255), nullable=True)

    __table_args__ = (
        db.UniqueConstraint("nombre", "tipo", name="uq_categorias_nombre_tipo"),
        db.CheckConstraint("tipo IN ('producto','insumo')", name="tipo_valido"),
    )

    def to_dict(self):
        return {"id": self.id, "nombre": self.nombre, "tipo": self.tipo, "descripcion": self.descripcion}


class Producto(TimestampMixin, db.Model):
    """Producto del menú que se vende en los pedidos."""

    __tablename__ = "productos"

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(120), nullable=False, unique=True)
    descripcion = db.Column(db.String(255), nullable=True)
    precio = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    categoria_id = db.Column(db.Integer, db.ForeignKey("categorias.id", ondelete="SET NULL"), nullable=True)
    tiempo_preparacion_min = db.Column(db.Integer, nullable=False, default=10)
    activo = db.Column(db.Boolean, nullable=False, default=True)

    categoria = db.relationship("Categoria")
    recetas = db.relationship("Receta", back_populates="producto")

    __table_args__ = (
        db.CheckConstraint("precio >= 0", name="precio_no_negativo"),
        db.CheckConstraint("tiempo_preparacion_min >= 0", name="tiempo_no_negativo"),
    )

    def receta_en(self, sucursal_id):
        return next((r for r in self.recetas if r.sucursal_id == sucursal_id), None)

    def to_dict(self, sucursal_id=None):
        data = {
            "id": self.id,
            "nombre": self.nombre,
            "descripcion": self.descripcion,
            "precio": float(self.precio or 0),
            "categoria_id": self.categoria_id,
            "categoria": self.categoria.nombre if self.categoria else None,
            "tiempo_preparacion_min": self.tiempo_preparacion_min,
            "activo": self.activo,
            **self._timestamps(),
        }
        if sucursal_id is not None:
            receta = self.receta_en(sucursal_id)
            data["receta_id"] = receta.id if receta else None
            data["receta"] = receta.nombre if receta else None
        return data
