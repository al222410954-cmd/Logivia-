from ..extensions import db
from ..utils.tiempo import ahora, iso, minutos_entre
from .base import TimestampMixin

TIPOS_PEDIDO = ("delivery", "pickup")
ESTADOS_PEDIDO = ("por_preparar", "en_cocina", "listo", "entregado", "cancelado")
ESTADOS_ACTIVOS = ("por_preparar", "en_cocina", "listo")

# Transiciones permitidas en el flujo operativo.
TRANSICIONES = {
    "por_preparar": ("en_cocina", "cancelado"),
    "en_cocina": ("listo", "por_preparar", "cancelado"),
    "listo": ("entregado", "en_cocina", "cancelado"),
    "entregado": (),
    "cancelado": (),
}

ETIQUETAS_ESTADO = {
    "por_preparar": "Por preparar",
    "en_cocina": "En cocina",
    "listo": "Listo para despacho",
    "entregado": "Entregado",
    "cancelado": "Cancelado",
}


class Pedido(TimestampMixin, db.Model):
    __tablename__ = "pedidos"

    id = db.Column(db.Integer, primary_key=True)
    numero = db.Column(db.Integer, nullable=False, unique=True, index=True)
    sucursal_id = db.Column(db.Integer, db.ForeignKey("sucursales.id", ondelete="RESTRICT"), nullable=False, index=True)
    cliente_id = db.Column(db.Integer, db.ForeignKey("clientes.id", ondelete="RESTRICT"), nullable=False)
    usuario_id = db.Column(db.Integer, db.ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True)
    tipo = db.Column(db.String(20), nullable=False, default="pickup")
    estado = db.Column(db.String(20), nullable=False, default="por_preparar", index=True)
    total = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    notas = db.Column(db.String(500), nullable=True)
    direccion_entrega = db.Column(db.String(255), nullable=True)
    tiempo_estimado_min = db.Column(db.Integer, nullable=False, default=25)

    # Control de descuento de inventario: evita descontar dos veces el mismo pedido.
    inventario_descontado = db.Column(db.Boolean, nullable=False, default=False)

    fecha_inicio_cocina = db.Column(db.DateTime, nullable=True)
    fecha_listo = db.Column(db.DateTime, nullable=True)
    fecha_entregado = db.Column(db.DateTime, nullable=True)
    fecha_cancelado = db.Column(db.DateTime, nullable=True)
    motivo_cancelacion = db.Column(db.String(255), nullable=True)

    cliente = db.relationship("Cliente", back_populates="pedidos", lazy="joined")
    usuario = db.relationship("Usuario")
    sucursal = db.relationship("Sucursal")
    detalles = db.relationship(
        "DetallePedido", back_populates="pedido", cascade="all, delete-orphan", lazy="selectin"
    )

    __table_args__ = (
        db.CheckConstraint("tipo IN ('delivery','pickup')", name="tipo_valido"),
        db.CheckConstraint(
            "estado IN ('por_preparar','en_cocina','listo','entregado','cancelado')", name="estado_valido"
        ),
        db.CheckConstraint("total >= 0", name="total_no_negativo"),
        db.CheckConstraint("tiempo_estimado_min > 0", name="tiempo_positivo"),
    )

    @property
    def codigo(self) -> str:
        return f"#{self.numero}"

    @property
    def minutos_transcurridos(self) -> int:
        fin = self.fecha_entregado or self.fecha_cancelado
        return minutos_entre(self.creado_en, fin)

    @property
    def atrasado(self) -> bool:
        if self.estado in ("cancelado",):
            return False
        if self.estado == "entregado":
            return self.minutos_transcurridos > self.tiempo_estimado_min
        return self.minutos_transcurridos > self.tiempo_estimado_min

    @property
    def editable(self) -> bool:
        return self.estado == "por_preparar"

    @property
    def total_articulos(self) -> int:
        return sum(d.cantidad for d in self.detalles)

    def recalcular_total(self):
        self.total = sum(float(d.subtotal) for d in self.detalles)

    def to_dict(self, detalle=True):
        data = {
            "id": self.id,
            "numero": self.numero,
            "codigo": self.codigo,
            "sucursal_id": self.sucursal_id,
            "cliente_id": self.cliente_id,
            "cliente": self.cliente.nombre if self.cliente else None,
            "cliente_telefono": self.cliente.telefono if self.cliente else None,
            "tipo": self.tipo,
            "estado": self.estado,
            "estado_etiqueta": ETIQUETAS_ESTADO.get(self.estado, self.estado),
            "transiciones": list(TRANSICIONES.get(self.estado, ())),
            "total": float(self.total or 0),
            "notas": self.notas,
            "direccion_entrega": self.direccion_entrega,
            "tiempo_estimado_min": self.tiempo_estimado_min,
            "minutos_transcurridos": self.minutos_transcurridos,
            "atrasado": self.atrasado,
            "editable": self.editable,
            "inventario_descontado": self.inventario_descontado,
            "total_articulos": self.total_articulos,
            "usuario": self.usuario.nombre if self.usuario else None,
            "fecha_inicio_cocina": iso(self.fecha_inicio_cocina),
            "fecha_listo": iso(self.fecha_listo),
            "fecha_entregado": iso(self.fecha_entregado),
            "fecha_cancelado": iso(self.fecha_cancelado),
            "motivo_cancelacion": self.motivo_cancelacion,
            "servidor_ahora": iso(ahora()),
            **self._timestamps(),
        }
        if detalle:
            data["detalles"] = [d.to_dict() for d in self.detalles]
        return data


class DetallePedido(TimestampMixin, db.Model):
    __tablename__ = "detalle_pedidos"

    id = db.Column(db.Integer, primary_key=True)
    pedido_id = db.Column(db.Integer, db.ForeignKey("pedidos.id", ondelete="CASCADE"), nullable=False, index=True)
    producto_id = db.Column(db.Integer, db.ForeignKey("productos.id", ondelete="RESTRICT"), nullable=False)
    cantidad = db.Column(db.Integer, nullable=False)
    precio_unitario = db.Column(db.Numeric(10, 2), nullable=False)
    subtotal = db.Column(db.Numeric(10, 2), nullable=False)
    notas = db.Column(db.String(255), nullable=True)

    pedido = db.relationship("Pedido", back_populates="detalles")
    producto = db.relationship("Producto", lazy="joined")

    __table_args__ = (
        db.UniqueConstraint("pedido_id", "producto_id", name="uq_detalle_pedidos_producto"),
        db.CheckConstraint("cantidad > 0", name="cantidad_positiva"),
        db.CheckConstraint("precio_unitario >= 0", name="precio_no_negativo"),
        db.CheckConstraint("subtotal >= 0", name="subtotal_no_negativo"),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "producto_id": self.producto_id,
            "producto": self.producto.nombre if self.producto else None,
            "cantidad": self.cantidad,
            "precio_unitario": float(self.precio_unitario),
            "subtotal": float(self.subtotal),
            "notas": self.notas,
        }
