"""Cálculo de indicadores y alertas del panel de operación."""
from ..models import ESTADOS_ACTIVOS, Insumo, Pedido, Producto
from ..utils.tiempo import ahora, minutos_entre, rango_dia

META_A_TIEMPO = 90  # % objetivo de entregas a tiempo
ESPERA_DESPACHO_MAX_MIN = 15


def _pedidos_del_dia(sucursal_id, offset=0):
    inicio, fin = rango_dia(offset)
    return Pedido.query.filter(
        Pedido.sucursal_id == sucursal_id, Pedido.creado_en >= inicio, Pedido.creado_en < fin
    ).all()


def estadisticas(sucursal_id: int) -> dict:
    hoy = _pedidos_del_dia(sucursal_id)
    ayer = _pedidos_del_dia(sucursal_id, -1)
    validos_hoy = [p for p in hoy if p.estado != "cancelado"]
    validos_ayer = [p for p in ayer if p.estado != "cancelado"]

    activos = Pedido.query.filter(
        Pedido.sucursal_id == sucursal_id, Pedido.estado.in_(ESTADOS_ACTIVOS)
    ).all()
    entregados = [p for p in validos_hoy if p.estado == "entregado"]

    if validos_ayer:
        variacion = round((len(validos_hoy) - len(validos_ayer)) / len(validos_ayer) * 100, 1)
    else:
        variacion = 100.0 if validos_hoy else 0.0

    a_tiempo = [p for p in entregados if minutos_entre(p.creado_en, p.fecha_entregado) <= p.tiempo_estimado_min]
    pct_a_tiempo = round(len(a_tiempo) / len(entregados) * 100) if entregados else None
    tiempo_promedio = (
        round(sum(minutos_entre(p.creado_en, p.fecha_entregado) for p in entregados) / len(entregados))
        if entregados else None
    )

    delivery = sum(1 for p in validos_hoy if p.tipo == "delivery")
    pickup = len(validos_hoy) - delivery
    total = len(validos_hoy)
    pct_delivery = round(delivery / total * 100) if total else 0
    pct_pickup = 100 - pct_delivery if total else 0

    ventas = round(sum(float(p.total) for p in validos_hoy), 2)
    por_hora = [0] * 24
    for p in validos_hoy:
        por_hora[p.creado_en.hour] += 1

    por_estado = {e: 0 for e in ("por_preparar", "en_cocina", "listo", "entregado", "cancelado")}
    for p in hoy:
        por_estado[p.estado] += 1
    for p in activos:  # activos de días previos también cuentan en operación
        if p not in hoy:
            por_estado[p.estado] += 1

    return {
        "pedidos_hoy": total,
        "pedidos_ayer": len(validos_ayer),
        "variacion_vs_ayer": variacion,
        "activos": len(activos),
        "completados": len(entregados),
        "cancelados": sum(1 for p in hoy if p.estado == "cancelado"),
        "entregas_a_tiempo": pct_a_tiempo,
        "meta_a_tiempo": META_A_TIEMPO,
        "tiempo_promedio_entrega": tiempo_promedio,
        "delivery": delivery,
        "pickup": pickup,
        "porcentaje_delivery": pct_delivery,
        "porcentaje_pickup": pct_pickup,
        "ventas_hoy": ventas,
        "ticket_promedio": round(ventas / total, 2) if total else 0,
        "pedidos_por_hora": por_hora,
        "por_estado": por_estado,
        "atrasados": sum(1 for p in activos if p.atrasado),
        "generado_en": ahora().isoformat(),
    }


def alertas(sucursal_id: int) -> list[dict]:
    resultado = []

    insumos = Insumo.query.filter_by(sucursal_id=sucursal_id).all()
    agotados = [i for i in insumos if i.estado == "agotado"]
    bajos = [i for i in insumos if i.estado == "bajo"]
    if agotados:
        resultado.append({
            "tipo": "insumo_agotado", "nivel": "danger", "icono": "x-octagon",
            "titulo": f"{len(agotados)} insumo{'s' if len(agotados) != 1 else ''} agotado{'s' if len(agotados) != 1 else ''}",
            "detalle": " · ".join(i.nombre for i in agotados[:4]) + ("…" if len(agotados) > 4 else ""),
            "accion": {"texto": "Revisar inventario", "url": "inventario.html?estado=agotado"},
            "items": [i.id for i in agotados],
        })
    if bajos:
        resultado.append({
            "tipo": "insumo_bajo", "nivel": "warning", "icono": "exclamation-triangle",
            "titulo": f"Aviso: {len(bajos)} insumo{'s' if len(bajos) != 1 else ''} con bajo stock",
            "detalle": " · ".join(
                f"{i.nombre} {float(i.stock_actual):g} {i.unidad}" for i in bajos[:3]
            ) + ("…" if len(bajos) > 3 else ""),
            "accion": {"texto": "Revisar inventario", "url": "inventario.html?estado=bajo"},
            "items": [i.id for i in bajos],
        })

    activos = Pedido.query.filter(
        Pedido.sucursal_id == sucursal_id, Pedido.estado.in_(ESTADOS_ACTIVOS)
    ).all()
    atrasados = [p for p in activos if p.atrasado and p.estado != "listo"]
    if atrasados:
        resultado.append({
            "tipo": "pedido_atrasado", "nivel": "danger", "icono": "alarm",
            "titulo": f"{len(atrasados)} pedido{'s' if len(atrasados) != 1 else ''} atrasado{'s' if len(atrasados) != 1 else ''}",
            "detalle": " · ".join(
                f"{p.codigo} ({p.minutos_transcurridos} min / meta {p.tiempo_estimado_min})" for p in atrasados[:4]
            ),
            "accion": {"texto": "Ver cocina", "url": "cocina.html"},
            "items": [p.id for p in atrasados],
        })

    esperando = [
        p for p in activos
        if p.estado == "listo" and minutos_entre(p.fecha_listo) > ESPERA_DESPACHO_MAX_MIN
    ]
    if esperando:
        resultado.append({
            "tipo": "despacho_demorado", "nivel": "warning", "icono": "bag-check",
            "titulo": f"{len(esperando)} pedido{'s' if len(esperando) != 1 else ''} listo{'s' if len(esperando) != 1 else ''} sin despachar",
            "detalle": f"Esperan más de {ESPERA_DESPACHO_MAX_MIN} min: " + ", ".join(p.codigo for p in esperando[:5]),
            "accion": {"texto": "Ver pedidos", "url": "dashboard.html?estado=listo"},
            "items": [p.id for p in esperando],
        })

    sin_receta = [
        p for p in Producto.query.filter_by(activo=True).all()
        if not (p.receta_en(sucursal_id) and p.receta_en(sucursal_id).ingredientes)
    ]
    if sin_receta:
        resultado.append({
            "tipo": "producto_sin_receta", "nivel": "info", "icono": "journal-x",
            "titulo": f"{len(sin_receta)} producto{'s' if len(sin_receta) != 1 else ''} sin receta configurada",
            "detalle": "No descontarán inventario: " + ", ".join(p.nombre for p in sin_receta[:4]),
            "accion": {"texto": "Configurar recetas", "url": "inventario.html#recetas"},
            "items": [p.id for p in sin_receta],
        })
    return resultado
