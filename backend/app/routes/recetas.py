"""Recetas, ingredientes y consumo estimado."""
from decimal import Decimal

from flask import Blueprint, g, request
from sqlalchemy import func

from ..extensions import db
from ..models import DetallePedido, IngredienteReceta, Insumo, Pedido, Producto, Receta
from ..utils.consultas import obtener_o_404
from ..utils.decorators import requiere_permiso
from ..utils.responses import ApiError, ok
from ..utils.tiempo import rango_dia
from ..utils.validators import Validador, get_json

bp = Blueprint("recetas", __name__, url_prefix="/api/recetas")


def _receta(rid):
    return obtener_o_404(Receta, rid, "Receta no encontrada.", g.sucursal_id)


def _validar(data, parcial=False):
    v = Validador(data, parcial)
    v.texto("nombre", requerido=True, max_len=120, min_len=2).texto("descripcion")
    v.entero("porciones", minimo=1, maximo=500).texto("instrucciones", max_len=5000)
    v.entero("producto_id", minimo=1).lista("ingredientes")
    datos = v.validar()
    if "producto_id" in data and data.get("producto_id") in (None, "", 0, "0"):
        datos["producto_id"] = None
    return datos


def _validar_producto(producto_id, receta_id=None):
    if not producto_id:
        return
    if not db.session.get(Producto, producto_id):
        raise ApiError("El producto no existe.", 422, {"producto_id": "No existe."})
    q = Receta.query.filter_by(sucursal_id=g.sucursal_id, producto_id=producto_id)
    if receta_id:
        q = q.filter(Receta.id != receta_id)
    otra = q.first()
    if otra:
        raise ApiError(f"El producto ya está vinculado a la receta «{otra.nombre}».", 409, {"producto_id": "Ya vinculado."})


def _validar_nombre(nombre, receta_id=None):
    q = Receta.query.filter(Receta.sucursal_id == g.sucursal_id, func.lower(Receta.nombre) == nombre.lower())
    if receta_id:
        q = q.filter(Receta.id != receta_id)
    if q.first():
        raise ApiError("Ya existe una receta con ese nombre.", 409, {"nombre": "Duplicada."})


def _parse_ingredientes(lista):
    resultado, vistos = [], set()
    for idx, item in enumerate(lista or []):
        if not isinstance(item, dict):
            raise ApiError("Formato de ingrediente no válido.", 422)
        v = Validador(item)
        v.entero("insumo_id", requerido=True, minimo=1).decimal("cantidad", requerido=True, permitir_cero=False)
        try:
            d = v.validar()
        except ApiError as e:
            raise ApiError(f"Ingrediente #{idx + 1}: revisa los datos.", 422, e.errores)
        if d["insumo_id"] in vistos:
            raise ApiError("Hay insumos repetidos en la receta.", 422, {"ingredientes": "Insumo duplicado."})
        insumo = db.session.get(Insumo, d["insumo_id"])
        if not insumo or insumo.sucursal_id != g.sucursal_id:
            raise ApiError(f"El insumo {d['insumo_id']} no existe en esta sucursal.", 422)
        vistos.add(d["insumo_id"])
        resultado.append(d)
    return resultado


def _vendidas_hoy(receta):
    if not receta.producto_id:
        return 0
    inicio, fin = rango_dia()
    total = (db.session.query(func.coalesce(func.sum(DetallePedido.cantidad), 0))
             .join(Pedido, Pedido.id == DetallePedido.pedido_id)
             .filter(Pedido.sucursal_id == g.sucursal_id, Pedido.estado != "cancelado",
                     Pedido.creado_en >= inicio, Pedido.creado_en < fin,
                     DetallePedido.producto_id == receta.producto_id)
             .scalar())
    return int(total or 0)


def _consumo(receta, porciones_objetivo=1):
    """Consumo estimado para N porciones y porciones posibles con el stock actual."""
    detalle, posibles = [], None
    porciones = max(receta.porciones, 1)
    for ing in receta.ingredientes:
        por_porcion = float(ing.cantidad) / porciones
        requerido = por_porcion * porciones_objetivo
        stock = float(ing.insumo.stock_actual)
        alcanza = int(stock // por_porcion) if por_porcion > 0 else 0
        posibles = alcanza if posibles is None else min(posibles, alcanza)
        detalle.append({
            "insumo_id": ing.insumo_id, "insumo": ing.insumo.nombre, "unidad": ing.insumo.unidad,
            "por_porcion": round(por_porcion, 4), "requerido": round(requerido, 3),
            "stock_actual": stock, "suficiente": stock >= requerido,
            "costo": round(requerido * float(ing.insumo.costo_unitario), 2),
        })
    vendidas = _vendidas_hoy(receta)
    return {
        "porciones": porciones_objetivo,
        "ingredientes": detalle,
        "costo_estimado": round(receta.costo_porcion * porciones_objetivo, 2),
        "porciones_posibles": posibles or 0,
        "insumo_limitante": min(detalle, key=lambda d: d["stock_actual"] / d["por_porcion"] if d["por_porcion"] else 0)["insumo"] if detalle else None,
        "vendidas_hoy": vendidas,
        "consumo_hoy": [
            {"insumo": d["insumo"], "unidad": d["unidad"], "cantidad": round(d["por_porcion"] * vendidas, 3)}
            for d in detalle
        ],
    }


@bp.get("")
@requiere_permiso("recetas", "inventario")
def listar():
    q = Receta.query.filter_by(sucursal_id=g.sucursal_id)
    texto = (request.args.get("q") or "").strip()
    if texto:
        q = q.filter(Receta.nombre.ilike(f"%{texto}%"))
    return ok([r.to_dict(detalle=False) for r in q.order_by(Receta.nombre).all()])


@bp.get("/<int:rid>")
@requiere_permiso("recetas", "inventario")
def obtener(rid):
    receta = _receta(rid)
    try:
        porciones = max(1, min(int(request.args.get("porciones", 1)), 1000))
    except ValueError:
        porciones = 1
    data = receta.to_dict()
    data["consumo"] = _consumo(receta, porciones)
    return ok(data)


@bp.post("")
@requiere_permiso("recetas")
def crear():
    data = get_json()
    datos = _validar(data)
    _validar_nombre(datos["nombre"])
    _validar_producto(datos.get("producto_id"))
    ingredientes = _parse_ingredientes(datos.pop("ingredientes", []))
    receta = Receta(sucursal_id=g.sucursal_id, porciones=datos.pop("porciones", None) or 1, **datos)
    for ing in ingredientes:
        receta.ingredientes.append(IngredienteReceta(insumo_id=ing["insumo_id"], cantidad=ing["cantidad"]))
    db.session.add(receta)
    db.session.commit()
    return ok(receta.to_dict(), 201, "Receta creada.")


@bp.put("/<int:rid>")
@requiere_permiso("recetas")
def actualizar(rid):
    receta = _receta(rid)
    datos = _validar(get_json(), parcial=True)
    if datos.get("nombre"):
        _validar_nombre(datos["nombre"], rid)
    if "producto_id" in datos:
        _validar_producto(datos["producto_id"], rid)
    if "ingredientes" in datos:
        nuevos = _parse_ingredientes(datos.pop("ingredientes"))
        actuales = {i.insumo_id: i for i in receta.ingredientes}
        ids_nuevos = {n["insumo_id"] for n in nuevos}
        for insumo_id, ing in list(actuales.items()):
            if insumo_id not in ids_nuevos:
                receta.ingredientes.remove(ing)
        for n in nuevos:
            if n["insumo_id"] in actuales:
                actuales[n["insumo_id"]].cantidad = n["cantidad"]
            else:
                receta.ingredientes.append(IngredienteReceta(insumo_id=n["insumo_id"], cantidad=n["cantidad"]))
    for k, v in datos.items():
        if k == "porciones" and v is None:
            continue
        setattr(receta, k, v)
    db.session.commit()
    db.session.refresh(receta)
    return ok(receta.to_dict(), mensaje="Receta actualizada.")


@bp.delete("/<int:rid>")
@requiere_permiso("recetas")
def eliminar(rid):
    receta = _receta(rid)
    db.session.delete(receta)
    db.session.commit()
    return ok(mensaje="Receta eliminada.")


# --- Ingredientes individuales ---------------------------------------------
@bp.post("/<int:rid>/ingredientes")
@requiere_permiso("recetas")
def agregar_ingrediente(rid):
    receta = _receta(rid)
    ing = _parse_ingredientes([get_json()])[0]
    existente = next((i for i in receta.ingredientes if i.insumo_id == ing["insumo_id"]), None)
    if existente:
        raise ApiError("El insumo ya forma parte de la receta; modifica su cantidad.", 409)
    receta.ingredientes.append(IngredienteReceta(insumo_id=ing["insumo_id"], cantidad=ing["cantidad"]))
    db.session.commit()
    return ok(receta.to_dict(), 201, "Ingrediente agregado.")


@bp.put("/<int:rid>/ingredientes/<int:ing_id>")
@requiere_permiso("recetas")
def modificar_ingrediente(rid, ing_id):
    receta = _receta(rid)
    ing = next((i for i in receta.ingredientes if i.id == ing_id), None)
    if not ing:
        raise ApiError("Ingrediente no encontrado.", 404)
    datos = Validador(get_json()).decimal("cantidad", requerido=True, permitir_cero=False).validar()
    ing.cantidad = Decimal(datos["cantidad"])
    db.session.commit()
    return ok(receta.to_dict(), mensaje="Cantidad actualizada.")


@bp.delete("/<int:rid>/ingredientes/<int:ing_id>")
@requiere_permiso("recetas")
def quitar_ingrediente(rid, ing_id):
    receta = _receta(rid)
    ing = next((i for i in receta.ingredientes if i.id == ing_id), None)
    if not ing:
        raise ApiError("Ingrediente no encontrado.", 404)
    receta.ingredientes.remove(ing)
    db.session.commit()
    return ok(receta.to_dict(), mensaje="Ingrediente eliminado de la receta.")
