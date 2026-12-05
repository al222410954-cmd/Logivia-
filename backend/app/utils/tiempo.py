"""Utilidades de fecha/hora.

LOGIVIA guarda fechas en hora local del servidor (naive) para que los reportes
"de hoy" coincidan con la jornada del restaurante sin configuración extra.
"""
from datetime import datetime, timedelta


def ahora() -> datetime:
    return datetime.now().replace(microsecond=0)


def inicio_del_dia(dt: datetime | None = None) -> datetime:
    dt = dt or ahora()
    return dt.replace(hour=0, minute=0, second=0, microsecond=0)


def rango_dia(offset_dias: int = 0):
    inicio = inicio_del_dia() + timedelta(days=offset_dias)
    return inicio, inicio + timedelta(days=1)


def iso(dt: datetime | None):
    return dt.isoformat() if dt else None


def minutos_entre(inicio: datetime | None, fin: datetime | None = None) -> int:
    if not inicio:
        return 0
    fin = fin or ahora()
    return max(0, int((fin - inicio).total_seconds() // 60))
