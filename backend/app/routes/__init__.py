from . import auth, catalogos, cocina, dashboard, insumos, pedidos, recetas, usuarios

BLUEPRINTS = [
    auth.bp, usuarios.bp, catalogos.bp, insumos.bp, recetas.bp, pedidos.bp, dashboard.bp, cocina.bp,
]
