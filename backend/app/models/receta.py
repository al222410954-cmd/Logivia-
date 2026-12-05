from ..extensions import db
from .base import TimestampMixin


class Receta(TimestampMixin, db.Model):
    """Receta de un producto del menú en una sucursal.

    Las cantidades de los ingredientes se expresan para el rendimiento
    indicado en `porciones`; el consumo por porción se calcula dividiendo.
    """

    __tablename__ = "recetas"

    id = db.Column(db.Integer, primary_key=True)
    sucursal_id = db.Column(db.Integer, db.ForeignKey("sucursales.id", ondelete="CASCADE"), nullable=False, index=True)
    producto_id = db.Column(db.Integer, db.ForeignKey("productos.id", ondelete="SET NULL"), nullable=True)
    nombre = db.Column(db.String(120), nullable=False)
    descripcion = db.Column(db.String(255), nullable=True)
    porciones = db.Column(db.Integer, nullable=False, default=1)
    instrucciones = db.Column(db.Text, nullable=True)

    producto = db.relationship("Producto", back_populates="recetas")
    ingredientes = db.relationship(
        "IngredienteReceta", back_populates="receta", cascade="all, delete-orphan", lazy="selectin"
    )

    __table_args__ = (
        db.UniqueConstraint("sucursal_id", "nombre", name="uq_recetas_sucursal_nombre"),
        db.UniqueConstraint("sucursal_id", "producto_id", name="uq_recetas_sucursal_producto"),
        db.CheckConstraint("porciones >= 1", name="porciones_minimas"),
    )

    @property
    def costo_total(self) -> float:
        return round(sum(i.costo for i in self.ingredientes), 2)

    @property
    def costo_porcion(self) -> float:
        return round(self.costo_total / max(self.porciones, 1), 2)

    def consumo_por_porcion(self):
        """Devuelve {insumo_id: cantidad} para una porción."""
        p = max(self.porciones, 1)
        return {i.insumo_id: float(i.cantidad) / p for i in self.ingredientes}

    def to_dict(self, detalle=True):
        data = {
            "id": self.id,
            "sucursal_id": self.sucursal_id,
            "producto_id": self.producto_id,
            "producto": self.producto.nombre if self.producto else None,
            "precio_venta": float(self.producto.precio) if self.producto else None,
            "nombre": self.nombre,
            "descripcion": self.descripcion,
            "porciones": self.porciones,
            "instrucciones": self.instrucciones,
            "total_ingredientes": len(self.ingredientes),
            "costo_total": self.costo_total,
            "costo_porcion": self.costo_porcion,
            **self._timestamps(),
        }
        if self.producto and float(self.producto.precio or 0) > 0:
            data["margen_porcentaje"] = round(
                (1 - self.costo_porcion / float(self.producto.precio)) * 100, 1
            )
        else:
            data["margen_porcentaje"] = None
        if detalle:
            data["ingredientes"] = [i.to_dict() for i in self.ingredientes]
        return data


class IngredienteReceta(TimestampMixin, db.Model):
    __tablename__ = "ingredientes_receta"

    id = db.Column(db.Integer, primary_key=True)
    receta_id = db.Column(db.Integer, db.ForeignKey("recetas.id", ondelete="CASCADE"), nullable=False, index=True)
    insumo_id = db.Column(db.Integer, db.ForeignKey("insumos.id", ondelete="RESTRICT"), nullable=False, index=True)
    cantidad = db.Column(db.Numeric(12, 3), nullable=False)

    receta = db.relationship("Receta", back_populates="ingredientes")
    insumo = db.relationship("Insumo", back_populates="ingredientes", lazy="joined")

    __table_args__ = (
        db.UniqueConstraint("receta_id", "insumo_id", name="uq_ingredientes_receta_insumo"),
        db.CheckConstraint("cantidad > 0", name="cantidad_positiva"),
    )

    @property
    def costo(self) -> float:
        return float(self.cantidad) * float(self.insumo.costo_unitario or 0) if self.insumo else 0.0

    def to_dict(self):
        porciones = max(self.receta.porciones, 1) if self.receta else 1
        return {
            "id": self.id,
            "insumo_id": self.insumo_id,
            "insumo": self.insumo.nombre if self.insumo else None,
            "categoria": self.insumo.categoria.nombre if self.insumo and self.insumo.categoria else None,
            "unidad": self.insumo.unidad if self.insumo else None,
            "cantidad": float(self.cantidad),
            "cantidad_porcion": round(float(self.cantidad) / porciones, 4),
            "costo": round(self.costo, 2),
            "stock_actual": float(self.insumo.stock_actual) if self.insumo else 0,
            "estado_insumo": self.insumo.estado if self.insumo else None,
        }
