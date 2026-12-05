"""Inventario de insumos y movimientos."""
from flask import Blueprint, g, request
from sqlalchemy import func

from ..extensions import db
from ..models import UNIDADES, Categoria, IngredienteReceta, Insumo, MovimientoInventario
from ..services import inventario_service
from ..utils.consultas import obtener_o_404
from ..utils.decorators import requiere_permiso
from ..utils.responses import ApiError, ok
from ..utils.validators import Validador, get_json

bp = Blueprint("insumos", __name__, url_prefix="/api")


def _insumo(iid):
    return obtener_o_404(Insumo, iid, "Insumo no encontrado.", g.sucursal_id)


def _validar(data, parcial=False):
    v = Validador(data, parcial)
    v.texto("nombre", requerido=True, max_len=120, min_len=2)
    v.entero("categoria_id", requerido=True, minimo=1)
    v.opcion("unidad", UNIDADES, requerido=True)
    v.decimal("stock_actual", requerido=not parcial, minimo=0)
    v.decimal("stock_minimo", requerido=True, minimo=0)
    v.decimal("costo_unitario", minimo=0)
    datos = v.validar()
    if datos.get("categoria_id"):
        cat = db.session.get(Categoria, datos["categoria_id"])
        if not cat or cat.tipo != "insumo":
            raise ApiError("Categoría de insumo no válida.", 422, {"categoria_id": "No válida."})
    return datos


def _duplicado(nombre, excluir=None):
    q = Insumo.query.filter(Insumo.sucursal_id == g.sucursal_id, func.lower(Insumo.nombre) == nombre.lower())
    if excluir:
        q = q.filter(Insumo.id != excluir)
    if q.first():
        raise ApiError("Ya existe un insumo con ese nombre en la sucursal.", 409, {"nombre": "Duplicado."})


@bp.get("/insumos")
@requiere_permiso("inventario", "recetas")
def listar():
    q = Insumo.query.filter_by(sucursal_id=g.sucursal_id)
    texto = (request.args.get("q") or "").strip()
    if texto:
        q = q.filter(Insumo.nombre.ilike(f"%{texto}%"))
    if request.args.get("categoria_id", "").isdigit():
        q = q.filter(Insumo.categoria_id == int(request.args["categoria_id"]))
    insumos = q.order_by(Insumo.nombre).all()
    estado = request.args.get("estado")
    if estado in ("normal", "bajo", "agotado"):
        insumos = [i for i in insumos if i.estado == estado]
    elif estado == "alerta":
        insumos = [i for i in insumos if i.estado != "normal"]

    todos = Insumo.query.filter_by(sucursal_id=g.sucursal_id).all()
    resumen = {
        "total": len(todos),
        "normal": sum(1 for i in todos if i.estado == "normal"),
        "bajo": sum(1 for i in todos if i.estado == "bajo"),
        "agotado": sum(1 for i in todos if i.estado == "agotado"),
        "valor_inventario": round(sum(float(i.stock_actual) * float(i.costo_unitario) for i in todos), 2),
    }
    return ok([i.to_dict() for i in insumos], resumen=resumen)


@bp.get("/insumos/<int:iid>")
@requiere_permiso("inventario", "recetas")
def obtener(iid):
    insumo = _insumo(iid)
    data = insumo.to_dict()
    data["recetas"] = [{"id": ing.receta.id, "nombre": ing.receta.nombre, "cantidad": float(ing.cantidad)}
                       for ing in insumo.ingredientes]
    return ok(data)


@bp.post("/insumos")
@requiere_permiso("inventario")
def crear():
    datos = _validar(get_json())
    _duplicado(datos["nombre"])
    stock_inicial = datos.pop("stock_actual")
    insumo = Insumo(sucursal_id=g.sucursal_id, stock_actual=0, **datos)
    db.session.add(insumo)
    db.session.flush()
    if stock_inicial > 0:
        inventario_service.registrar_movimiento(insumo, "entrada", stock_inicial, "Stock inicial", g.usuario.id)
    db.session.commit()
    return ok(insumo.to_dict(), 201, "Insumo registrado.")


@bp.put("/insumos/<int:iid>")
@requiere_permiso("inventario")
def actualizar(iid):
    insumo = _insumo(iid)
    datos = _validar(get_json(), parcial=True)
    if datos.get("nombre"):
        _duplicado(datos["nombre"], iid)
    nuevo_stock = datos.pop("stock_actual", None)
    for k, v in datos.items():
        if v is not None:
            setattr(insumo, k, v)
    if nuevo_stock is not None:
        inventario_service.ajustar_stock(insumo, nuevo_stock, g.usuario.id, "Ajuste desde edición de insumo")
    db.session.commit()
    return ok(insumo.to_dict(), mensaje="Insumo actualizado.")


@bp.delete("/insumos/<int:iid>")
@requiere_permiso("inventario")
def eliminar(iid):
    insumo = _insumo(iid)
    usos = IngredienteReceta.query.filter_by(insumo_id=iid).count()
    if usos:
        raise ApiError(f"El insumo se usa en {usos} receta(s). Quítalo de las recetas antes de eliminarlo.", 409)
    db.session.delete(insumo)
    db.session.commit()
    return ok(mensaje="Insumo eliminado.")


def _movimiento(iid, tipo):
    insumo = _insumo(iid)
    v = Validador(get_json())
    v.decimal("cantidad", requerido=True, permitir_cero=False).texto("motivo", max_len=255)
    datos = v.validar()
    mov = inventario_service.registrar_movimiento(
        insumo, tipo, datos["cantidad"],
        datos.get("motivo") or ("Entrada de inventario" if tipo == "entrada" else "Salida de inventario"),
        g.usuario.id,
    )
    db.session.commit()
    return ok({"insumo": insumo.to_dict(), "movimiento": mov.to_dict()}, 201,
              "Entrada registrada." if tipo == "entrada" else "Salida registrada.")


@bp.post("/insumos/<int:iid>/entrada")
@requiere_permiso("inventario")
def entrada(iid):
    return _movimiento(iid, "entrada")


@bp.post("/insumos/<int:iid>/salida")
@requiere_permiso("inventario")
def salida(iid):
    return _movimiento(iid, "salida")


@bp.get("/insumos/<int:iid>/movimientos")
@requiere_permiso("inventario")
def movimientos_insumo(iid):
    _insumo(iid)
    movs = (MovimientoInventario.query.filter_by(insumo_id=iid)
            .order_by(MovimientoInventario.creado_en.desc(), MovimientoInventario.id.desc()).limit(50).all())
    return ok([m.to_dict() for m in movs])


@bp.get("/inventario/movimientos")
@requiere_permiso("inventario")
def movimientos():
    limite = min(int(request.args.get("limite", 30) or 30), 200)
    q = MovimientoInventario.query.filter_by(sucursal_id=g.sucursal_id)
    if request.args.get("tipo"):
        q = q.filter_by(tipo=request.args["tipo"])
    movs = q.order_by(MovimientoInventario.creado_en.desc(), MovimientoInventario.id.desc()).limit(limite).all()
    return ok([m.to_dict() for m in movs])
