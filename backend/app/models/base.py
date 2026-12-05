from ..extensions import db
from ..utils.tiempo import ahora, iso


class TimestampMixin:
    """Registra fechas de creación y modificación en todas las entidades."""

    creado_en = db.Column(db.DateTime, nullable=False, default=ahora)
    actualizado_en = db.Column(db.DateTime, nullable=False, default=ahora, onupdate=ahora)

    def _timestamps(self):
        return {"creado_en": iso(self.creado_en), "actualizado_en": iso(self.actualizado_en)}
