from ..extensions import db
from .base import TimestampMixin

UNIDADES = ("kg", "g", "l", "ml", "pz", "paq", "caja", "rollo")


class Insumo(TimestampMixin, db.Model):
    """Insumo (ingrediente, empaque, envase…) con existencias por sucursal."""

    __tablename__ = "insumos"

    id = db.Column(db.Integer, primary_key=True)
    sucursal_id = db.Column(db.Integer, db.ForeignKey("sucursales.id", ondelete="CASCADE"), nullable=False, index=True)
    categoria_id = db.Column(db.Integer, db.ForeignKey("categorias.id", ondelete="SET NULL"), nullable=True)
    nombre = db.Column(db.String(120), nullable=False)
    unidad = db.Column(db.String(10), nullable=False, default="pz")
    stock_actual = db.Column(db.Numeric(12, 3), nullable=False, default=0)
    stock_minimo = db.Column(db.Numeric(12, 3), nullable=False, default=0)
    costo_unitario = db.Column(db.Numeric(10, 2), nullable=False, default=0)

    sucursal = db.relationship("Sucursal")
    categoria = db.relationship("Categoria")
    ingredientes = db.relationship("IngredienteReceta", back_populates="insumo")

    __table_args__ = (
        db.UniqueConstraint("sucursal_id", "nombre", name="uq_insumos_sucursal_nombre"),
        db.CheckConstraint("stock_actual >= 0", name="stock_no_negativo"),
        db.CheckConstraint("stock_minimo >= 0", name="minimo_no_negativo"),
        db.CheckConstraint("costo_unitario >= 0", name="costo_no_negativo"),
    )

    @property
    def estado(self) -> str:
        actual = float(self.stock_actual or 0)
        if actual <= 0:
            return "agotado"
        if actual <= float(self.stock_minimo or 0):
            return "bajo"
        return "normal"

    def to_dict(self):
        return {
            "id": self.id,
            "sucursal_id": self.sucursal_id,
            "categoria_id": self.categoria_id,
            "categoria": self.categoria.nombre if self.categoria else "Otros",
            "nombre": self.nombre,
            "unidad": self.unidad,
            "stock_actual": float(self.stock_actual or 0),
            "stock_minimo": float(self.stock_minimo or 0),
            "costo_unitario": float(self.costo_unitario or 0),
            "estado": self.estado,
            "en_recetas": len(self.ingredientes),
            **self._timestamps(),
        }
