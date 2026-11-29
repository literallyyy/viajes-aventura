"""Pruebas de la API REST.  Ejecutar con:  python -m unittest -v"""

import logging
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from api import crear_app
from database import BaseDatos
from modelos import Usuario
from repositorios import UsuarioRepositorio
from seguridad import Autenticacion, GestorPassword

CLAVE = "Clave#Segura1"
logging.disable(logging.CRITICAL)


class PruebasApi(unittest.TestCase):
    def setUp(self):
        GestorPassword.rondas = 4
        self.carpeta = tempfile.TemporaryDirectory()
        ruta = Path(self.carpeta.name) / "api.db"
        self.app = crear_app(ruta)
        self.cliente_http = self.app.test_client()
        # El administrador se crea igual que en la primera ejecución de la consola.
        Autenticacion(UsuarioRepositorio(BaseDatos(ruta))).registrar_usuario(
            "Admin", "admin@viajes.cl", CLAVE, CLAVE, rol=Usuario.ROL_ADMIN)
        self.token_admin = self.login("admin@viajes.cl")

    def tearDown(self):
        self.carpeta.cleanup()

    # ------------------------------------------------------------ utilidades
    def login(self, correo, password=CLAVE):
        r = self.cliente_http.post("/api/sesion", json={"correo": correo, "password": password})
        return r.get_json().get("token")

    def con_token(self, token):
        return {"Authorization": f"Bearer {token}"}

    def crear_catalogo(self):
        h = self.con_token(self.token_admin)
        d1 = self.cliente_http.post("/api/destinos", headers=h, json={
            "nombre": "Cusco", "pais": "Perú", "costo_base": 300000}).get_json()
        d2 = self.cliente_http.post("/api/destinos", headers=h, json={
            "nombre": "Machu Picchu", "pais": "Perú", "costo_base": 500000}).get_json()
        hoy = date.today()
        r = self.cliente_http.post("/api/paquetes", headers=h, json={
            "nombre": "Ruta Inca", "fecha_inicio": str(hoy + timedelta(days=10)),
            "fecha_fin": str(hoy + timedelta(days=15)), "cupos": 3,
            "costo_adicional": 100000, "destinos": [d1["id"], d2["id"]]})
        self.assertEqual(r.status_code, 201)
        return r.get_json()

    def registrar_cliente(self, correo="ana@correo.cl"):
        r = self.cliente_http.post("/api/usuarios", json={
            "nombre": "Ana Pérez", "correo": correo, "password": CLAVE, "confirmacion": CLAVE})
        self.assertEqual(r.status_code, 201)
        return self.login(correo)

    # ------------------------------------------------------------ pruebas
    def test_login_entrega_token_y_no_expone_hash(self):
        r = self.cliente_http.post("/api/sesion", json={"correo": "admin@viajes.cl", "password": CLAVE})
        self.assertEqual(r.status_code, 201)
        datos = r.get_json()
        self.assertTrue(datos["token"])
        self.assertNotIn("password_hash", datos["usuario"])

    def test_login_incorrecto_responde_401_con_mensaje_generico(self):
        r1 = self.cliente_http.post("/api/sesion", json={"correo": "admin@viajes.cl", "password": "x"})
        r2 = self.cliente_http.post("/api/sesion", json={"correo": "nadie@correo.cl", "password": "x"})
        self.assertEqual((r1.status_code, r2.status_code), (401, 401))
        self.assertEqual(r1.get_json(), r2.get_json())

    def test_rutas_protegidas_exigen_token_valido(self):
        self.assertEqual(self.cliente_http.get("/api/reservas").status_code, 401)
        r = self.cliente_http.get("/api/reservas", headers=self.con_token("token-falso"))
        self.assertEqual(r.status_code, 401)

    def test_cerrar_sesion_invalida_el_token(self):
        h = self.con_token(self.token_admin)
        self.assertEqual(self.cliente_http.delete("/api/sesion", headers=h).status_code, 204)
        self.assertEqual(self.cliente_http.get("/api/reservas", headers=h).status_code, 401)

    def test_crud_de_destinos_con_get_post_put_delete(self):
        h = self.con_token(self.token_admin)
        creado = self.cliente_http.post("/api/destinos", headers=h, json={
            "nombre": "Bariloche", "pais": "Argentina", "costo_base": 410000})
        self.assertEqual(creado.status_code, 201)
        id_d = creado.get_json()["id"]
        r = self.cliente_http.put(f"/api/destinos/{id_d}", headers=h, json={"costo_base": 450000})
        self.assertEqual(r.get_json()["costo_base"], 450000)
        self.assertEqual(self.cliente_http.get(f"/api/destinos/{id_d}").status_code, 200)
        self.assertEqual(self.cliente_http.delete(f"/api/destinos/{id_d}", headers=h).status_code, 204)
        self.assertEqual(self.cliente_http.get(f"/api/destinos/{id_d}").status_code, 404)

    def test_cliente_no_puede_crear_destinos(self):
        token = self.registrar_cliente()
        r = self.cliente_http.post("/api/destinos", headers=self.con_token(token), json={
            "nombre": "Lima", "pais": "Perú", "costo_base": 1000})
        self.assertEqual(r.status_code, 403)

    def test_datos_invalidos_responden_400(self):
        h = self.con_token(self.token_admin)
        r = self.cliente_http.post("/api/destinos", headers=h, json={"nombre": "X", "pais": "", "costo_base": -5})
        self.assertEqual(r.status_code, 400)
        r = self.cliente_http.post("/api/destinos", headers=h, data="no es json",
                                   content_type="application/json")
        self.assertEqual(r.status_code, 400)

    def test_paquete_calcula_precio_por_persona(self):
        paquete = self.crear_catalogo()
        self.assertEqual(paquete["precio_por_persona"], 900000)
        r = self.cliente_http.get(f"/api/paquetes/{paquete['id']}/cotizacion?personas=2")
        self.assertEqual(r.get_json()["monto_total"], 1800000)

    def test_reserva_historial_y_cancelacion(self):
        paquete = self.crear_catalogo()
        h = self.con_token(self.registrar_cliente())
        r = self.cliente_http.post("/api/reservas", headers=h,
                                   json={"id_paquete": paquete["id"], "cantidad_personas": 2})
        self.assertEqual(r.status_code, 201)
        reserva = r.get_json()
        self.assertEqual(reserva["monto_total"], 1800000)
        self.assertEqual(len(self.cliente_http.get("/api/reservas", headers=h).get_json()), 1)
        r = self.cliente_http.put(f"/api/reservas/{reserva['id']}/cancelar", headers=h)
        self.assertEqual(r.get_json()["estado"], "CANCELADA")

    def test_api_no_permite_sobreventa(self):
        paquete = self.crear_catalogo()  # 3 cupos
        h = self.con_token(self.registrar_cliente())
        ok = self.cliente_http.post("/api/reservas", headers=h, json={"id_paquete": paquete["id"], "cantidad_personas": 3})
        exceso = self.cliente_http.post("/api/reservas", headers=h, json={"id_paquete": paquete["id"], "cantidad_personas": 1})
        self.assertEqual((ok.status_code, exceso.status_code), (201, 409))

    def test_cliente_no_cancela_reservas_ajenas(self):
        paquete = self.crear_catalogo()
        h_ana = self.con_token(self.registrar_cliente())
        reserva = self.cliente_http.post("/api/reservas", headers=h_ana,
                                         json={"id_paquete": paquete["id"], "cantidad_personas": 1}).get_json()
        h_luis = self.con_token(self.registrar_cliente("luis@correo.cl"))
        r = self.cliente_http.put(f"/api/reservas/{reserva['id']}/cancelar", headers=h_luis)
        self.assertEqual(r.status_code, 404)


if __name__ == "__main__":
    unittest.main()
