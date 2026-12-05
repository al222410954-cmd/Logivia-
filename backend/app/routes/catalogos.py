"""Catálogos: sucursales, categorías, productos del menú y clientes."""
from flask import Blueprint, g, request
from sqlalchemy import func, or_

from ..extensions import db
from ..models import TIPOS_PEDIDO, Categoria, Cliente, DetallePedido, Insumo, Pedido, Producto, Sucursal, Usuario
from ..utils.consultas import obtener_o_404
from ..utils.decorators import login_requerido, requiere_permiso, solo_admin
from ..utils.responses import ApiError, ok
from ..utils.validators import Validador, get_json

bp = Blueprint("catalogos", __name__, url_prefix="/api")


# ---------------------------------------------------------------- sucursales
@bp.get("/sucursales")
@login_requerido
def listar_sucursales():
    q = Sucursal.query.order_by(Sucursal.nombre)
    if not g.usuario.es_admin and g.usuario.sucursal_id:
        q = q.filter(Sucursal.id == g.usuario.sucursal_id)
    return ok([s.to_dict() for s in q.all()])


def _validar_sucursal(data, parcial=False):
    v = Validador(data, parcial)
    v.texto("nombre", requerido=True, max_len=120, min_len=2).texto("direccion").texto("telefono", max_len=30)
    return v.booleano("activa").validar()


@bp.post("/sucursales")
@solo_admin
def crear_sucursal():
    datos = _validar_sucursal(get_json())
    if Sucursal.query.filter(func.lower(Sucursal.nombre) == datos["nombre"].lower()).first():
        raise ApiError("Ya existe una sucursal con ese nombre.", 409, {"nombre": "Duplicado."})
    s = Sucursal(**datos)
    db.session.add(s)
    db.session.commit()
    return ok(s.to_dict(), 201, "Sucursal creada.")


@bp.put("/sucursales/<int:sid>")
@solo_admin
def actualizar_sucursal(sid):
    s = obtener_o_404(Sucursal, sid, "Sucursal no encontrada.")
    datos = _validar_sucursal(get_json(), parcial=True)
    if datos.get("nombre") and Sucursal.query.filter(
        func.lower(Sucursal.nombre) == datos["nombre"].lower(), Sucursal.id != sid
    ).first():
        raise ApiError("Ya existe una sucursal con ese nombre.", 409, {"nombre": "Duplicado."})
    if datos.get("activa") is False and sid == g.sucursal_id:
        raise ApiError("No puedes desactivar la sucursal de tu sesión actual.", 409)
    for k, v in datos.items():
        setattr(s, k, v)
    db.session.commit()
    return ok(s.to_dict(), mensaje="Sucursal actualizada.")


@bp.delete("/sucursales/<int:sid>")
@solo_admin
def eliminar_sucursal(sid):
    s = obtener_o_404(Sucursal, sid, "Sucursal no encontrada.")
    if sid == g.sucursal_id:
        raise ApiError("No puedes eliminar la sucursal de tu sesión actual.", 409)
    if Pedido.query.filter_by(sucursal_id=sid).first():
        raise ApiError("La sucursal tiene pedidos registrados; desactívala en lugar de eliminarla.", 409)
    Usuario.query.filter_by(sucursal_id=sid).update({"sucursal_id": None})
    db.session.delete(s)
    db.session.commit()
    return ok(mensaje="Sucursal eliminada.")


# ---------------------------------------------------------------- categorías
@bp.get("/categorias")
@login_requerido
def listar_categorias():
    q = Categoria.query
    if request.args.get("tipo") in ("producto", "insumo"):
        q = q.filter_by(tipo=request.args["tipo"])
    return ok([c.to_dict() for c in q.order_by(Categoria.tipo, Categoria.nombre).all()])


@bp.post("/categorias")
@requiere_permiso("inventario", "recetas")
def crear_categoria():
    v = Validador(get_json())
    v.texto("nombre", requerido=True, max_len=80, min_len=2).opcion("tipo", ("producto", "insumo"), requerido=True)
    datos = v.texto("descripcion").validar()
    if Categoria.query.filter(func.lower(Categoria.nombre) == datos["nombre"].lower(), Categoria.tipo == datos["tipo"]).first():
        raise ApiError("La categoría ya existe.", 409, {"nombre": "Duplicada."})
    c = Categoria(**datos)
    db.session.add(c)
    db.session.commit()
    return ok(c.to_dict(), 201, "Categoría creada.")


@bp.put("/categorias/<int:cid>")
@requiere_permiso("inventario", "recetas")
def actualizar_categoria(cid):
    c = obtener_o_404(Categoria, cid, "Categoría no encontrada.")
    datos = Validador(get_json(), True).texto("nombre", max_len=80, min_len=2).texto("descripcion").validar()
    if datos.get("nombre") and Categoria.query.filter(
        func.lower(Categoria.nombre) == datos["nombre"].lower(), Categoria.tipo == c.tipo, Categoria.id != cid
    ).first():
        raise ApiError("La categoría ya existe.", 409, {"nombre": "Duplicada."})
    for k, v in datos.items():
        setattr(c, k, v)
    db.session.commit()
    return ok(c.to_dict(), mensaje="Categoría actualizada.")


@bp.delete("/categorias/<int:cid>")
@requiere_permiso("inventario", "recetas")
def eliminar_categoria(cid):
    c = obtener_o_404(Categoria, cid, "Categoría no encontrada.")
    en_uso = Insumo.query.filter_by(categoria_id=cid).count() + Producto.query.filter_by(categoria_id=cid).count()
    if en_uso:
        raise ApiError(f"La categoría está asignada a {en_uso} registro(s); reasígnalos antes de eliminarla.", 409)
    db.session.delete(c)
    db.session.commit()
    return ok(mensaje="Categoría eliminada.")


# ----------------------------------------------------------------- productos
def _validar_producto(data, parcial=False):
    v = Validador(data, parcial)
    v.texto("nombre", requerido=True, max_len=120, min_len=2).texto("descripcion")
    v.decimal("precio", requerido=True, minimo=0).entero("categoria_id", minimo=1)
    v.entero("tiempo_preparacion_min", minimo=0, maximo=240).booleano("activo")
    datos = v.validar()
    if datos.get("categoria_id"):
        cat = db.session.get(Categoria, datos["categoria_id"])
        if not cat or cat.tipo != "producto":
            raise ApiError("Categoría de producto no válida.", 422, {"categoria_id": "No válida."})
    return datos


@bp.get("/productos")
@login_requerido
def listar_productos():
    q = Producto.query
    if request.args.get("activos") == "1":
        q = q.filter_by(activo=True)
    texto = (request.args.get("q") or "").strip()
    if texto:
        q = q.filter(Producto.nombre.ilike(f"%{texto}%"))
    return ok([p.to_dict(g.sucursal_id) for p in q.order_by(Producto.nombre).all()])


@bp.post("/productos")
@requiere_permiso("recetas")
def crear_producto():
    datos = _validar_producto(get_json())
    if Producto.query.filter(func.lower(Producto.nombre) == datos["nombre"].lower()).first():
        raise ApiError("Ya existe un producto con ese nombre.", 409, {"nombre": "Duplicado."})
    p = Producto(**datos)
    db.session.add(p)
    db.session.commit()
    return ok(p.to_dict(g.sucursal_id), 201, "Producto creado.")


@bp.put("/productos/<int:pid>")
@requiere_permiso("recetas")
def actualizar_producto(pid):
    p = obtener_o_404(Producto, pid, "Producto no encontrado.")
    datos = _validar_producto(get_json(), parcial=True)
    if datos.get("nombre") and Producto.query.filter(
        func.lower(Producto.nombre) == datos["nombre"].lower(), Producto.id != pid
    ).first():
        raise ApiError("Ya existe un producto con ese nombre.", 409, {"nombre": "Duplicado."})
    for k, v in datos.items():
        setattr(p, k, v)
    db.session.commit()
    return ok(p.to_dict(g.sucursal_id), mensaje="Producto actualizado.")


@bp.delete("/productos/<int:pid>")
@requiere_permiso("recetas")
def eliminar_producto(pid):
    p = obtener_o_404(Producto, pid, "Producto no encontrado.")
    if DetallePedido.query.filter_by(producto_id=pid).first():
        p.activo = False
        db.session.commit()
        return ok(p.to_dict(g.sucursal_id), mensaje="El producto tiene ventas registradas: se desactivó en lugar de eliminarse.")
    for r in list(p.recetas):
        r.producto_id = None
    db.session.delete(p)
    db.session.commit()
    return ok(mensaje="Producto eliminado.")


# ------------------------------------------------------------------ clientes
@bp.get("/clientes")
@requiere_permiso("operacion")
def listar_clientes():
    q = Cliente.query
    texto = (request.args.get("q") or "").strip()
    if texto:
        like = f"%{texto}%"
        q = q.filter(or_(Cliente.nombre.ilike(like), Cliente.telefono.ilike(like)))
    return ok([c.to_dict() for c in q.order_by(Cliente.nombre).limit(25).all()])


def _validar_cliente(data, parcial=False):
    v = Validador(data, parcial)
    v.texto("nombre", requerido=True, max_len=120, min_len=2).texto("telefono", max_len=30)
    return v.email("email").texto("direccion").validar()


@bp.post("/clientes")
@requiere_permiso("operacion")
def crear_cliente():
    datos = _validar_cliente(get_json())
    if Cliente.query.filter_by(nombre=datos["nombre"], telefono=datos.get("telefono")).first():
        raise ApiError("El cliente ya está registrado.", 409)
    c = Cliente(**{k: v for k, v in datos.items() if v is not None})
    db.session.add(c)
    db.session.commit()
    return ok(c.to_dict(), 201, "Cliente registrado.")


@bp.put("/clientes/<int:cid>")
@requiere_permiso("operacion")
def actualizar_cliente(cid):
    c = obtener_o_404(Cliente, cid, "Cliente no encontrado.")
    for k, v in _validar_cliente(get_json(), parcial=True).items():
        setattr(c, k, v)
    db.session.commit()
    return ok(c.to_dict(), mensaje="Cliente actualizado.")


@bp.get("/catalogos/opciones")
@login_requerido
def opciones():
    """Valores permitidos para selects del frontend."""
    from ..models import UNIDADES
    return ok({"unidades": list(UNIDADES), "tipos_pedido": list(TIPOS_PEDIDO)})
