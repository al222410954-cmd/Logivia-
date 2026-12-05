"""Inicialización de la base de datos con datos de demostración.

Uso:
    python init_db.py            # crea tablas y carga datos si la BD está vacía
    python init_db.py --reset    # borra todo y vuelve a sembrar
"""
import random
from datetime import timedelta
from decimal import Decimal

from .extensions import db
from .models import (
    Categoria,
    IngredienteReceta,
    Insumo,
    Pedido,
    Producto,
    Receta,
    Sucursal,
    Usuario,
)
from .services import inventario_service, pedido_service
from .utils.tiempo import ahora

CREDENCIALES = {
    "admin": {"usuario": "admin", "email": "admin@logivia.com", "password": "Admin123!"},
    "empleado": {"usuario": "cocina", "email": "empleado@logivia.com", "password": "Empleado123!"},
}

CATEGORIAS_INSUMO = ["Ingredientes", "Material de empaque", "Envases", "Bebidas", "Otros"]
CATEGORIAS_PRODUCTO = ["Hamburguesas", "Tacos", "Complementos", "Bebidas", "Postres"]

# nombre, categoría, unidad, stock final, stock mínimo, costo unitario
INSUMOS = [
    ("Carne de res molida", "Ingredientes", "kg", 14.5, 5, 165),
    ("Pan para hamburguesa", "Ingredientes", "pz", 72, 30, 6.5),
    ("Queso cheddar", "Ingredientes", "kg", 3.2, 1, 158),
    ("Lechuga", "Ingredientes", "kg", 2.4, 1, 32),
    ("Jitomate", "Ingredientes", "kg", 4.1, 1.5, 28),
    ("Tortilla de maíz", "Ingredientes", "pz", 260, 80, 1.1),
    ("Carne al pastor", "Ingredientes", "kg", 7.8, 3, 148),
    ("Cebolla", "Ingredientes", "kg", 3.5, 1, 22),
    ("Cilantro", "Ingredientes", "kg", 0.6, 0.2, 40),
    ("Limón", "Ingredientes", "kg", 2.2, 1, 30),
    ("Papa congelada", "Ingredientes", "kg", 11, 4, 46),
    ("Aceite vegetal", "Ingredientes", "l", 9, 3, 38),
    ("Harina de trigo", "Ingredientes", "kg", 6, 2, 19),
    ("Chocolate semiamargo", "Ingredientes", "kg", 1.8, 0.5, 210),
    ("Huevo", "Ingredientes", "pz", 90, 30, 3.2),
    ("Bolsa kraft mediana", "Material de empaque", "pz", 22, 50, 2.4),
    ("Caja para hamburguesa", "Material de empaque", "pz", 120, 40, 3.8),
    ("Vasos 16 oz", "Envases", "pz", 18, 60, 1.9),
    ("Contenedor 1 L", "Envases", "pz", 85, 30, 4.5),
    ("Refresco de cola 600 ml", "Bebidas", "pz", 48, 24, 11),
    ("Agua natural 600 ml", "Bebidas", "pz", 0, 24, 6),
    ("Servilletas", "Otros", "paq", 14, 5, 18),
]

# nombre, categoría, precio, tiempo preparación
PRODUCTOS = [
    ("Hamburguesa clásica", "Hamburguesas", 129, 12, "Carne de res, lechuga y jitomate"),
    ("Hamburguesa doble queso", "Hamburguesas", 159, 14, "Doble carne con queso cheddar"),
    ("Tacos al pastor (5 pz)", "Tacos", 95, 9, "Con cebolla, cilantro y limón"),
    ("Papas a la francesa", "Complementos", 49, 7, "Porción mediana"),
    ("Refresco de cola", "Bebidas", 30, 1, "600 ml"),
    ("Limonada natural", "Bebidas", 38, 3, "16 oz"),
    ("Agua natural", "Bebidas", 25, 1, "600 ml"),
    ("Brownie de chocolate", "Postres", 45, 2, "Porción individual"),
]

# receta → producto, porciones, ingredientes (insumo, cantidad total para las porciones)
RECETAS = [
    ("Hamburguesa clásica", "Hamburguesa clásica", 1, [
        ("Carne de res molida", 0.15), ("Pan para hamburguesa", 1), ("Lechuga", 0.02),
        ("Jitomate", 0.03), ("Caja para hamburguesa", 1), ("Servilletas", 0.05)]),
    ("Hamburguesa doble queso", "Hamburguesa doble queso", 1, [
        ("Carne de res molida", 0.3), ("Pan para hamburguesa", 1), ("Queso cheddar", 0.05),
        ("Caja para hamburguesa", 1), ("Servilletas", 0.05)]),
    ("Tacos al pastor", "Tacos al pastor (5 pz)", 1, [
        ("Tortilla de maíz", 5), ("Carne al pastor", 0.15), ("Cebolla", 0.02), ("Cilantro", 0.01),
        ("Limón", 0.03), ("Contenedor 1 L", 1)]),
    ("Papas a la francesa", "Papas a la francesa", 1, [
        ("Papa congelada", 0.2), ("Aceite vegetal", 0.03), ("Bolsa kraft mediana", 1)]),
    ("Refresco servido", "Refresco de cola", 1, [("Refresco de cola 600 ml", 1)]),
    ("Limonada natural", "Limonada natural", 1, [("Limón", 0.08), ("Vasos 16 oz", 1)]),
    ("Brownie de chocolate", "Brownie de chocolate", 12, [
        ("Harina de trigo", 0.3), ("Chocolate semiamargo", 0.4), ("Huevo", 4)]),
]

CLIENTES = [
    ("Ana López", "5512340001", "Av. Juárez 120, Centro"), ("Luis Mendoza", "5512340002", None),
    ("Carla Díaz", "5512340003", "Calle 5 de Mayo 44"), ("Diego Torres", "5512340004", None),
    ("Sofía García", "5512340005", "Insurgentes Sur 980"), ("Pablo Ramírez", "5512340006", None),
    ("Valeria Cruz", "5512340007", "Reforma 222"), ("Jorge Herrera", "5512340008", None),
    ("Daniela Ortiz", "5512340009", "Colima 31, Roma"), ("Miguel Castro", "5512340010", None),
    ("Fernanda Ruiz", "5512340011", "Durango 145"), ("Andrés Flores", "5512340012", None),
]


def _crear_catalogos():
    cats = {}
    for n in CATEGORIAS_INSUMO:
        cats[("insumo", n)] = Categoria(nombre=n, tipo="insumo")
    for n in CATEGORIAS_PRODUCTO:
        cats[("producto", n)] = Categoria(nombre=n, tipo="producto")
    db.session.add_all(cats.values())

    productos = {}
    for nombre, cat, precio, tiempo, desc in PRODUCTOS:
        productos[nombre] = Producto(nombre=nombre, categoria=cats[("producto", cat)], precio=Decimal(str(precio)),
                                     tiempo_preparacion_min=tiempo, descripcion=desc)
    db.session.add_all(productos.values())
    db.session.flush()
    return cats, productos


def _crear_inventario(sucursal, cats, productos, admin_id):
    insumos = {}
    for nombre, cat, unidad, _final, minimo, costo in INSUMOS:
        ins = Insumo(sucursal_id=sucursal.id, categoria=cats[("insumo", cat)], nombre=nombre, unidad=unidad,
                     stock_actual=0, stock_minimo=Decimal(str(minimo)), costo_unitario=Decimal(str(costo)))
        db.session.add(ins)
        insumos[nombre] = ins
    db.session.flush()
    # Recepción inicial generosa (se ajusta al conteo físico al final de la siembra).
    for ins in insumos.values():
        inventario_service.registrar_movimiento(ins, "entrada", 2000, "Recepción inicial de proveedor", admin_id)

    for nombre, producto, porciones, ingredientes in RECETAS:
        receta = Receta(sucursal_id=sucursal.id, nombre=nombre, producto=productos[producto], porciones=porciones,
                        descripcion=f"Receta estándar de {nombre.lower()}",
                        instrucciones="1. Preparar insumos.\n2. Cocinar según estándar.\n3. Emplatar y empacar.")
        for ins_nombre, cant in ingredientes:
            receta.ingredientes.append(IngredienteReceta(insumo=insumos[ins_nombre], cantidad=Decimal(str(cant))))
        db.session.add(receta)
    db.session.flush()
    return insumos


def _crear_pedido(rng, admin, sucursal, cliente, tipo, productos, minutos_atras, estado, items=None):
    if items is None:
        disponibles = [p for p in productos.values() if p.nombre not in ("Limonada natural",)]
        elegidos = rng.sample(disponibles, rng.randint(1, 3))
        items = [{"producto_id": p.id, "cantidad": rng.randint(1, 2)} for p in elegidos]
    data = {
        "tipo": tipo,
        "cliente": {"nombre": cliente[0], "telefono": cliente[1], "direccion": cliente[2]},
        "items": items,
    }
    pedido, _ = pedido_service.crear_pedido(data, admin, sucursal.id)
    creado = ahora() - timedelta(minutes=minutos_atras)
    pedido.creado_en = creado
    flujo = ["por_preparar", "en_cocina", "listo", "entregado"]
    if estado == "cancelado":
        pedido_service.cambiar_estado(pedido, "cancelado", admin, "Cliente canceló por teléfono")
        pedido.fecha_cancelado = creado + timedelta(minutes=3)
    else:
        for siguiente in flujo[1: flujo.index(estado) + 1]:
            pedido_service.cambiar_estado(pedido, siguiente, admin)
        transcurrido = minutos_atras
        if pedido.fecha_inicio_cocina:
            pedido.fecha_inicio_cocina = creado + timedelta(minutes=min(3, transcurrido))
        if pedido.fecha_listo:
            pedido.fecha_listo = creado + timedelta(minutes=min(pedido.tiempo_estimado_min - 6, transcurrido))
        if pedido.fecha_entregado:
            # ~90 % a tiempo
            dur = pedido.tiempo_estimado_min - rng.randint(1, 8) if rng.random() < 0.9 else pedido.tiempo_estimado_min + rng.randint(3, 12)
            pedido.fecha_entregado = creado + timedelta(minutes=min(dur, transcurrido))
    return pedido


def _crear_pedidos(rng, admin, sucursal, productos, historicos_hoy, ayer):
    total_minutos_hoy = max(ahora().hour * 60 + ahora().minute - 30, 60)
    # Pedidos de ayer (para la variación diaria)
    for _ in range(ayer):
        cli = rng.choice(CLIENTES)
        pedido = _crear_pedido(rng, admin, sucursal, cli, rng.choice(["delivery", "pickup", "delivery"]),
                               productos, rng.randint(total_minutos_hoy + 120, total_minutos_hoy + 900), "entregado")
        pedido.actualizado_en = pedido.fecha_entregado
    # Histórico de hoy, entregados
    for _ in range(historicos_hoy):
        cli = rng.choice(CLIENTES)
        _crear_pedido(rng, admin, sucursal, cli, "delivery" if rng.random() < 0.62 else "pickup",
                      productos, rng.randint(45, total_minutos_hoy), "entregado")
    _crear_pedido(rng, admin, sucursal, rng.choice(CLIENTES), "pickup", productos, 95, "cancelado")


def _pedidos_activos(rng, admin, sucursal, productos):
    p = productos
    activos = [
        (CLIENTES[5], "pickup", 4, "listo", [{"producto_id": p["Tacos al pastor (5 pz)"].id, "cantidad": 2}]),
        (CLIENTES[4], "delivery", 12, "listo", [
            {"producto_id": p["Hamburguesa clásica"].id, "cantidad": 1},
            {"producto_id": p["Papas a la francesa"].id, "cantidad": 2},
            {"producto_id": p["Refresco de cola"].id, "cantidad": 1}]),
        (CLIENTES[3], "pickup", 9, "en_cocina", [
            {"producto_id": p["Hamburguesa doble queso"].id, "cantidad": 1}]),
        (CLIENTES[2], "delivery", 31, "en_cocina", [
            {"producto_id": p["Hamburguesa clásica"].id, "cantidad": 2, "notas": "Una sin cebolla"},
            {"producto_id": p["Brownie de chocolate"].id, "cantidad": 2}]),
        (CLIENTES[1], "pickup", 5, "por_preparar", [
            {"producto_id": p["Tacos al pastor (5 pz)"].id, "cantidad": 1},
            {"producto_id": p["Refresco de cola"].id, "cantidad": 2}]),
        (CLIENTES[0], "delivery", 2, "por_preparar", [
            {"producto_id": p["Hamburguesa doble queso"].id, "cantidad": 2, "notas": "Término bien cocido"},
            {"producto_id": p["Papas a la francesa"].id, "cantidad": 2}]),
    ]
    for cli, tipo, minutos, estado, items in activos:
        pedido = _crear_pedido(rng, admin, sucursal, cli, tipo, productos, minutos, estado, items)
        if cli is CLIENTES[0]:
            pedido.notas = "Tocar el timbre dos veces"
        if estado == "listo":
            pedido.fecha_listo = pedido.creado_en + timedelta(minutes=max(minutos - 2, 1))


def _conteo_fisico(insumos, admin_id):
    finales = {n: f for n, _c, _u, f, _m, _co in INSUMOS}
    for nombre, ins in insumos.items():
        inventario_service.ajustar_stock(ins, Decimal(str(finales[nombre])), admin_id, "Conteo físico de apertura")


def sembrar(reset: bool = False, verbose: bool = True):
    if reset:
        db.drop_all()
    db.create_all()
    if Usuario.query.first():
        if verbose:
            print("La base de datos ya contiene información. Usa --reset para regenerarla.")
        return False

    rng = random.Random(2026)
    centro = Sucursal(nombre="Sucursal Centro", direccion="Av. Juárez 100, Centro", telefono="5550001000")
    norte = Sucursal(nombre="Sucursal Norte", direccion="Av. Politécnico 2500", telefono="5550002000")
    db.session.add_all([centro, norte])
    db.session.flush()

    admin = Usuario(nombre="Mario Ruiz", usuario=CREDENCIALES["admin"]["usuario"],
                    email=CREDENCIALES["admin"]["email"], rol="admin")
    admin.set_password(CREDENCIALES["admin"]["password"])
    empleado = Usuario(nombre="Laura Méndez", usuario=CREDENCIALES["empleado"]["usuario"],
                       email=CREDENCIALES["empleado"]["email"], rol="empleado", sucursal_id=centro.id)
    empleado.permisos = ["operacion", "cocina"]
    empleado.set_password(CREDENCIALES["empleado"]["password"])
    db.session.add_all([admin, empleado])
    db.session.flush()

    cats, productos = _crear_catalogos()
    insumos_centro = _crear_inventario(centro, cats, productos, admin.id)
    insumos_norte = _crear_inventario(norte, cats, productos, admin.id)

    _crear_pedidos(rng, admin, centro, productos, historicos_hoy=40, ayer=42)
    _pedidos_activos(rng, admin, centro, productos)
    _crear_pedidos(rng, admin, norte, productos, historicos_hoy=12, ayer=10)

    _conteo_fisico(insumos_centro, admin.id)
    _conteo_fisico(insumos_norte, admin.id)
    db.session.commit()

    if verbose:
        print("✔ Base de datos inicializada con datos de demostración")
        print(f"  Sucursales: {Sucursal.query.count()} · Insumos: {Insumo.query.count()} · "
              f"Recetas: {Receta.query.count()} · Productos: {Producto.query.count()} · Pedidos: {Pedido.query.count()}")
        print(f"  Admin    → {CREDENCIALES['admin']['email']} / {CREDENCIALES['admin']['password']}")
        print(f"  Empleado → {CREDENCIALES['empleado']['email']} / {CREDENCIALES['empleado']['password']}")
    return True
