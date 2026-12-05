import json

from werkzeug.security import check_password_hash, generate_password_hash

from ..extensions import db
from .base import TimestampMixin

ROLES = ("admin", "empleado")

# Módulos sobre los que se pueden asignar permisos a un empleado.
PERMISOS_DISPONIBLES = {
    "operacion": "Ver dashboard y gestionar pedidos",
    "inventario": "Gestionar insumos y movimientos de inventario",
    "recetas": "Gestionar recetas y productos",
    "cocina": "Usar la pantalla de cocina",
}


class Usuario(TimestampMixin, db.Model):
    __tablename__ = "usuarios"

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(120), nullable=False)
    usuario = db.Column(db.String(60), nullable=False, unique=True, index=True)
    email = db.Column(db.String(160), nullable=False, unique=True, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    rol = db.Column(db.String(20), nullable=False, default="empleado")
    _permisos = db.Column("permisos", db.Text, nullable=False, default="[]")
    activo = db.Column(db.Boolean, nullable=False, default=True)
    sucursal_id = db.Column(db.Integer, db.ForeignKey("sucursales.id", ondelete="SET NULL"), nullable=True)
    ultimo_acceso = db.Column(db.DateTime, nullable=True)

    sucursal = db.relationship("Sucursal", back_populates="usuarios")

    __table_args__ = (
        db.CheckConstraint("rol IN ('admin','empleado')", name="rol_valido"),
    )

    # --- contraseña -------------------------------------------------------
    def set_password(self, password: str):
        self.password_hash = generate_password_hash(password, method="pbkdf2:sha256:600000")

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    # --- permisos ---------------------------------------------------------
    @property
    def permisos(self) -> list[str]:
        try:
            return [p for p in json.loads(self._permisos or "[]") if p in PERMISOS_DISPONIBLES]
        except (ValueError, TypeError):
            return []

    @permisos.setter
    def permisos(self, valores):
        valores = valores or []
        self._permisos = json.dumps(sorted({p for p in valores if p in PERMISOS_DISPONIBLES}))

    @property
    def es_admin(self) -> bool:
        return self.rol == "admin"

    def tiene_permiso(self, permiso: str) -> bool:
        return self.es_admin or permiso in self.permisos

    def permisos_efectivos(self) -> list[str]:
        return list(PERMISOS_DISPONIBLES) if self.es_admin else self.permisos

    def puede_acceder_sucursal(self, sucursal_id: int) -> bool:
        return self.es_admin or self.sucursal_id is None or self.sucursal_id == sucursal_id

    @property
    def iniciales(self) -> str:
        partes = [p for p in self.nombre.split() if p]
        return "".join(p[0] for p in partes[:2]).upper() or "U"

    def to_dict(self):
        return {
            "id": self.id,
            "nombre": self.nombre,
            "usuario": self.usuario,
            "email": self.email,
            "rol": self.rol,
            "permisos": self.permisos_efectivos(),
            "permisos_asignados": self.permisos,
            "activo": self.activo,
            "sucursal_id": self.sucursal_id,
            "sucursal": self.sucursal.nombre if self.sucursal else None,
            "iniciales": self.iniciales,
            **self._timestamps(),
        }


class TokenRevocado(db.Model):
    """Lista de tokens JWT revocados (logout)."""

    __tablename__ = "tokens_revocados"

    id = db.Column(db.Integer, primary_key=True)
    jti = db.Column(db.String(64), nullable=False, unique=True, index=True)
    expira_en = db.Column(db.DateTime, nullable=False)
