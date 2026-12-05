"""Lógica de negocio de inventario.

Reglas clave:
* Toda variación de stock genera un registro en movimientos_inventario.
* El stock nunca puede quedar negativo (validación + CHECK en la BD).
* El descuento por pedido es idempotente: se marca el pedido con una
  actualización condicional (UPDATE … WHERE inventario_descontado = false),
  de modo que dos peticiones simultáneas no pueden descontar dos veces.
"""
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import update

from ..extensions import db
from ..models import Insumo, MovimientoInventario, Pedido
from ..utils.responses import ApiError

ENTRADAS = {"entrada", "devolucion_pedido"}
SALIDAS = {"salida", "consumo_pedido"}
Q = Decimal("0.001")


def _d(valor) -> Decimal:
    return Decimal(str(valor or 0)).quantize(Q, rounding=ROUND_HALF_UP)


def registrar_movimiento(insumo: Insumo, tipo: str, cantidad, motivo=None, usuario_id=None, pedido_id=None):
    cantidad = _d(cantidad)
    if cantidad <= 0:
        raise ApiError("La cantidad debe ser mayor que cero.", 422, {"cantidad": "Debe ser mayor que cero."})
    anterior = _d(insumo.stock_actual)
    if tipo in ENTRADAS:
        resultante = anterior + cantidad
    elif tipo in SALIDAS:
        resultante = anterior - cantidad
        if resultante < 0:
            raise ApiError(
                f"Stock insuficiente de «{insumo.nombre}»: disponible {anterior.normalize()} {insumo.unidad}, "
                f"solicitado {cantidad.normalize()} {insumo.unidad}.",
                409,
                {"cantidad": "La salida supera el stock disponible."},
            )
    else:
        raise ApiError("Tipo de movimiento no válido.", 422)

    insumo.stock_actual = resultante
    mov = MovimientoInventario(
        insumo_id=insumo.id,
        sucursal_id=insumo.sucursal_id,
        pedido_id=pedido_id,
        usuario_id=usuario_id,
        tipo=tipo,
        cantidad=cantidad,
        stock_anterior=anterior,
        stock_resultante=resultante,
        motivo=(motivo or "")[:255] or None,
    )
    db.session.add(mov)
    return mov


def ajustar_stock(insumo: Insumo, nuevo_stock, usuario_id=None, motivo="Ajuste manual"):
    """Fija el stock a un valor concreto dejando rastro como 'ajuste'."""
    nuevo = _d(nuevo_stock)
    if nuevo < 0:
        raise ApiError("El stock no puede ser negativo.", 422, {"stock_actual": "No puede ser negativo."})
    anterior = _d(insumo.stock_actual)
    if nuevo == anterior:
        return None
    insumo.stock_actual = nuevo
    mov = MovimientoInventario(
        insumo_id=insumo.id,
        sucursal_id=insumo.sucursal_id,
        usuario_id=usuario_id,
        tipo="ajuste",
        cantidad=abs(nuevo - anterior),
        stock_anterior=anterior,
        stock_resultante=nuevo,
        motivo=motivo,
    )
    db.session.add(mov)
    return mov


def calcular_consumo(pedido: Pedido):
    """Devuelve ({insumo_id: Decimal}, [productos sin receta])."""
    consumo = defaultdict(Decimal)
    sin_receta = []
    for det in pedido.detalles:
        receta = det.producto.receta_en(pedido.sucursal_id) if det.producto else None
        if not receta or not receta.ingredientes:
            sin_receta.append(det.producto.nombre if det.producto else f"Producto {det.producto_id}")
            continue
        porciones = Decimal(max(receta.porciones, 1))
        for ing in receta.ingredientes:
            consumo[ing.insumo_id] += _d(Decimal(str(ing.cantidad)) * det.cantidad / porciones)
    return dict(consumo), sin_receta


def verificar_disponibilidad(consumo: dict) -> list[dict]:
    faltantes = []
    for insumo_id, requerido in consumo.items():
        insumo = db.session.get(Insumo, insumo_id)
        disponible = _d(insumo.stock_actual) if insumo else Decimal(0)
        if requerido > disponible:
            faltantes.append({
                "insumo_id": insumo_id,
                "insumo": insumo.nombre if insumo else "Desconocido",
                "unidad": insumo.unidad if insumo else "",
                "requerido": float(requerido),
                "disponible": float(disponible),
            })
    return faltantes


def descontar_pedido(pedido: Pedido, usuario_id=None):
    """Descuenta los insumos del pedido una única vez."""
    db.session.flush()
    marcado = db.session.execute(
        update(Pedido)
        .where(Pedido.id == pedido.id, Pedido.inventario_descontado.is_(False))
        .values(inventario_descontado=True)
        .execution_options(synchronize_session=False)
    ).rowcount
    if not marcado:
        return [], []  # ya se había descontado: operación idempotente
    pedido.inventario_descontado = True

    consumo, sin_receta = calcular_consumo(pedido)
    faltantes = verificar_disponibilidad(consumo)
    if faltantes:
        detalle = ", ".join(
            f"{f['insumo']} (requiere {round(f['requerido'], 3)} {f['unidad']}, hay {round(f['disponible'], 3)})"
            for f in faltantes
        )
        raise ApiError(f"Inventario insuficiente para el pedido: {detalle}.", 409, {"faltantes": faltantes})

    movimientos = []
    for insumo_id, cantidad in consumo.items():
        if cantidad <= 0:
            continue
        insumo = db.session.get(Insumo, insumo_id)
        movimientos.append(registrar_movimiento(
            insumo, "consumo_pedido", cantidad, f"Consumo pedido {pedido.codigo}", usuario_id, pedido.id
        ))
    return movimientos, sin_receta


def revertir_pedido(pedido: Pedido, usuario_id=None, motivo=None):
    """Devuelve al inventario lo descontado por el pedido (cancelación o edición)."""
    db.session.flush()
    desmarcado = db.session.execute(
        update(Pedido)
        .where(Pedido.id == pedido.id, Pedido.inventario_descontado.is_(True))
        .values(inventario_descontado=False)
        .execution_options(synchronize_session=False)
    ).rowcount
    if not desmarcado:
        return []
    pedido.inventario_descontado = False

    neto = defaultdict(Decimal)
    movs = MovimientoInventario.query.filter(
        MovimientoInventario.pedido_id == pedido.id,
        MovimientoInventario.tipo.in_(("consumo_pedido", "devolucion_pedido")),
    ).all()
    for m in movs:
        signo = 1 if m.tipo == "consumo_pedido" else -1
        neto[m.insumo_id] += signo * _d(m.cantidad)

    devueltos = []
    for insumo_id, cantidad in neto.items():
        if cantidad > 0:
            insumo = db.session.get(Insumo, insumo_id)
            if insumo:
                devueltos.append(registrar_movimiento(
                    insumo, "devolucion_pedido", cantidad,
                    motivo or f"Devolución pedido {pedido.codigo}", usuario_id, pedido.id,
                ))
    return devueltos
