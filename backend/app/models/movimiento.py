from ..extensions import db
from .base import TimestampMixin

TIPOS_MOVIMIENTO = ("entrada", "salida", "consumo_pedido", "devolucion_pedido", "ajuste")


class MovimientoInventario(TimestampMixin, db.Model):
    """Bitácora de cada cambio de existencias (auditoría completa)."""

    __tablename__ = "movimientos_inventario"

    id = db.Column(db.Integer, primary_key=True)
    insumo_id = db.Column(db.Integer, db.ForeignKey("insumos.id", ondelete="CASCADE"), nullable=False, index=True)
    sucursal_id = db.Column(db.Integer, db.ForeignKey("sucursales.id", ondelete="CASCADE"), nullable=False)
    pedido_id = db.Column(db.Integer, db.ForeignKey("pedidos.id", ondelete="SET NULL"), nullable=True, index=True)
    usuario_id = db.Column(db.Integer, db.ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True)
    tipo = db.Column(db.String(20), nullable=False)
    cantidad = db.Column(db.Numeric(12, 3), nullable=False)
    stock_anterior = db.Column(db.Numeric(12, 3), nullable=False)
    stock_resultante = db.Column(db.Numeric(12, 3), nullable=False)
    motivo = db.Column(db.String(255), nullable=True)

    insumo = db.relationship("Insumo")
    usuario = db.relationship("Usuario")
    pedido = db.relationship("Pedido")

    __table_args__ = (
        db.CheckConstraint("cantidad > 0", name="cantidad_positiva"),
        db.CheckConstraint("stock_resultante >= 0", name="resultante_no_negativo"),
        db.CheckConstraint(
            "tipo IN ('entrada','salida','consumo_pedido','devolucion_pedido','ajuste')", name="tipo_valido"
        ),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "insumo_id": self.insumo_id,
            "insumo": self.insumo.nombre if self.insumo else None,
            "unidad": self.insumo.unidad if self.insumo else None,
            "pedido_id": self.pedido_id,
            "pedido": self.pedido.codigo if self.pedido else None,
            "tipo": self.tipo,
            "cantidad": float(self.cantidad),
            "stock_anterior": float(self.stock_anterior),
            "stock_resultante": float(self.stock_resultante),
            "motivo": self.motivo,
            "usuario": self.usuario.nombre if self.usuario else None,
            "creado_en": self.creado_en.isoformat() if self.creado_en else None,
        }
