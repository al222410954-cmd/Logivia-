"""Pruebas de integración de la API de LOGIVIA.

Ejecutar desde backend/:   python -m unittest discover -s tests -v
Usan una base SQLite en memoria con los datos de demostración.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402
from app.seed import sembrar  # noqa: E402


class BaseTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app("testing")
        self.ctx = self.app.app_context()
        self.ctx.push()
        sembrar(reset=True, verbose=False)
        self.c = self.app.test_client()
        self.admin = self.login("admin@logivia.com", "Admin123!")
        self.emp = self.login("cocina", "Empleado123!")

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    def login(self, usuario, password, sucursal_id=1):
        r = self.c.post("/api/auth/login", json={"usuario": usuario, "password": password, "sucursal_id": sucursal_id})
        self.assertEqual(r.status_code, 200, r.get_json())
        return {"Authorization": f"Bearer {r.get_json()['data']['token']}"}

    def stock(self, insumo_id):
        return self.c.get(f"/api/insumos/{insumo_id}", headers=self.admin).get_json()["data"]["stock_actual"]


class AuthTest(BaseTest):
    def test_credenciales_invalidas(self):
        r = self.c.post("/api/auth/login", json={"usuario": "admin", "password": "x", "sucursal_id": 1})
        self.assertEqual(r.status_code, 401)

    def test_ruta_protegida_sin_token(self):
        self.assertEqual(self.c.get("/api/insumos").status_code, 401)

    def test_logout_revoca_token(self):
        self.assertEqual(self.c.post("/api/auth/logout", headers=self.admin).status_code, 200)
        self.assertEqual(self.c.get("/api/auth/me", headers=self.admin).status_code, 401)

    def test_permisos_empleado(self):
        self.assertEqual(self.c.get("/api/insumos", headers=self.emp).status_code, 403)
        self.assertEqual(self.c.get("/api/usuarios", headers=self.emp).status_code, 403)
        self.assertEqual(self.c.get("/api/cocina/pedidos", headers=self.emp).status_code, 200)

    def test_empleado_no_accede_a_otra_sucursal(self):
        r = self.c.post("/api/auth/login", json={"usuario": "cocina", "password": "Empleado123!", "sucursal_id": 2})
        self.assertEqual(r.status_code, 403)


class InventarioTest(BaseTest):
    def test_entrada_y_salida(self):
        antes = self.stock(1)
        self.assertEqual(self.c.post("/api/insumos/1/entrada", headers=self.admin, json={"cantidad": 2}).status_code, 201)
        self.assertAlmostEqual(self.stock(1), antes + 2)
        self.assertEqual(self.c.post("/api/insumos/1/salida", headers=self.admin, json={"cantidad": 99999}).status_code, 409)
        self.assertEqual(self.c.post("/api/insumos/1/salida", headers=self.admin, json={"cantidad": -1}).status_code, 422)

    def test_insumo_duplicado(self):
        r = self.c.post("/api/insumos", headers=self.admin, json={
            "nombre": "Huevo", "categoria_id": 1, "unidad": "pz", "stock_actual": 1, "stock_minimo": 1})
        self.assertEqual(r.status_code, 409)

    def test_no_elimina_insumo_en_receta(self):
        self.assertEqual(self.c.delete("/api/insumos/1", headers=self.admin).status_code, 409)


class PedidosTest(BaseTest):
    def crear(self, cantidad=2):
        return self.c.post("/api/pedidos", headers=self.admin, json={
            "tipo": "pickup", "cliente": {"nombre": "Prueba"}, "items": [{"producto_id": 1, "cantidad": cantidad}]})

    def test_descuento_y_devolucion(self):
        antes = self.stock(1)  # carne de res: 0.15 kg por hamburguesa clásica
        r = self.crear(2)
        self.assertEqual(r.status_code, 201)
        pid = r.get_json()["data"]["id"]
        self.assertAlmostEqual(self.stock(1), antes - 0.3, places=3)
        # Edición: recalcula sin duplicar
        self.c.put(f"/api/pedidos/{pid}", headers=self.admin, json={"items": [{"producto_id": 1, "cantidad": 1}]})
        self.assertAlmostEqual(self.stock(1), antes - 0.15, places=3)
        # Cancelación antes de cocina: devuelve insumos
        self.c.patch(f"/api/pedidos/{pid}/estado", headers=self.admin, json={"estado": "cancelado"})
        self.assertAlmostEqual(self.stock(1), antes, places=3)

    def test_descuento_idempotente(self):
        from app.models import Pedido
        from app.services import inventario_service
        pid = self.crear(1).get_json()["data"]["id"]
        despues = self.stock(1)
        pedido = db.session.get(Pedido, pid)
        inventario_service.descontar_pedido(pedido)
        db.session.commit()
        self.assertAlmostEqual(self.stock(1), despues, places=3)

    def test_inventario_insuficiente(self):
        r = self.c.post("/api/pedidos", headers=self.admin, json={
            "tipo": "pickup", "cliente": {"nombre": "X Y"}, "items": [{"producto_id": 6, "cantidad": 500}]})
        self.assertEqual(r.status_code, 409)

    def test_flujo_cocina(self):
        pid = self.crear(1).get_json()["data"]["id"]
        for esperado in ("en_cocina", "listo", "entregado"):
            r = self.c.patch(f"/api/cocina/pedidos/{pid}/estado", headers=self.emp, json={})
            self.assertEqual(r.get_json()["data"]["estado"], esperado)
        r = self.c.patch(f"/api/cocina/pedidos/{pid}/estado", headers=self.emp, json={})
        self.assertEqual(r.status_code, 409)

    def test_transicion_invalida(self):
        pid = self.crear(1).get_json()["data"]["id"]
        r = self.c.patch(f"/api/pedidos/{pid}/estado", headers=self.admin, json={"estado": "entregado"})
        self.assertEqual(r.status_code, 409)


class DashboardTest(BaseTest):
    def test_estadisticas_y_alertas(self):
        s = self.c.get("/api/dashboard/estadisticas", headers=self.admin).get_json()["data"]
        self.assertGreater(s["pedidos_hoy"], 0)
        self.assertEqual(s["porcentaje_delivery"] + s["porcentaje_pickup"], 100)
        tipos = {a["tipo"] for a in self.c.get("/api/dashboard/alertas", headers=self.admin).get_json()["data"]}
        self.assertIn("insumo_bajo", tipos)
        self.assertIn("insumo_agotado", tipos)


if __name__ == "__main__":
    unittest.main()
