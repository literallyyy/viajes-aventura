"""Pruebas automatizadas del sistema.  Ejecutar con:  python -m unittest -v"""

import logging
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

from database import BaseDatos
from errores import ErrorAutenticacion, ErrorNegocio, ErrorPermiso, ErrorValidacion
from modelos import Usuario
from repositorios import (DestinoRepositorio, PaqueteRepositorio,
                          ReservaRepositorio, UsuarioRepositorio)
from seguridad import Autenticacion, GestorPassword
from servicios import GestionDestinos, GestionPaquetes, GestionReservas

CLAVE = "Clave#Segura1"
logging.disable(logging.CRITICAL)  # los eventos de seguridad no se imprimen durante las pruebas


class PruebasSistema(unittest.TestCase):
    def setUp(self):
        GestorPassword.rondas = 4  # pruebas rápidas; en producción se usan 12
        self.carpeta = tempfile.TemporaryDirectory()
        bd = BaseDatos(Path(self.carpeta.name) / "prueba.db")
        bd.inicializar()
        self.repo_usuarios = UsuarioRepositorio(bd)
        self.auth = Autenticacion(self.repo_usuarios)
        self.destinos = GestionDestinos(DestinoRepositorio(bd))
        self.paquetes = GestionPaquetes(PaqueteRepositorio(bd), self.destinos)
        self.reservas = GestionReservas(ReservaRepositorio(bd), self.paquetes)

        self.admin = self.auth.registrar_usuario("Admin", "admin@viajes.cl", CLAVE, CLAVE,
                                                 rol=Usuario.ROL_ADMIN)
        self.cliente = self.auth.registrar_usuario("Ana Pérez", "ana@correo.cl", CLAVE, CLAVE)
        self.d1 = self.destinos.registrar(self.admin, "Cusco", "Perú", "", 300000)
        self.d2 = self.destinos.registrar(self.admin, "Machu Picchu", "Perú", "", 500000)
        hoy = date.today()
        self.paquete = self.paquetes.crear(self.admin, "Ruta Inca", hoy + timedelta(days=10),
                                           hoy + timedelta(days=15), 5, 100000,
                                           [self.d1.id, self.d2.id])

    def tearDown(self):
        self.carpeta.cleanup()

    # ---------------------------------------------------------------- seguridad
    def test_password_se_guarda_como_hash_bcrypt(self):
        usuario = self.repo_usuarios.buscar_por_correo("ana@correo.cl")
        self.assertNotEqual(usuario.password_hash, CLAVE)
        self.assertTrue(usuario.password_hash.startswith("$2"))

    def test_rechaza_password_debil(self):
        with self.assertRaises(ErrorValidacion):
            self.auth.registrar_usuario("Luis", "luis@correo.cl", "12345678", "12345678")

    def test_rechaza_correo_duplicado_sin_importar_mayusculas(self):
        with self.assertRaises(ErrorValidacion):
            self.auth.registrar_usuario("Ana", "ANA@correo.cl", CLAVE, CLAVE)

    def test_login_correcto(self):
        usuario = self.auth.iniciar_sesion("ana@correo.cl", CLAVE)
        self.assertEqual(usuario.id, self.cliente.id)

    def test_mismo_mensaje_para_correo_inexistente_y_clave_incorrecta(self):
        with self.assertRaises(ErrorAutenticacion) as inexistente:
            self.auth.iniciar_sesion("nadie@correo.cl", CLAVE)
        with self.assertRaises(ErrorAutenticacion) as incorrecta:
            self.auth.iniciar_sesion("ana@correo.cl", "Otra#Clave1")
        self.assertEqual(str(inexistente.exception), str(incorrecta.exception))

    def test_bloqueo_tras_tres_intentos_y_desbloqueo_al_vencer(self):
        for _ in range(3):
            with self.assertRaises(ErrorAutenticacion):
                self.auth.iniciar_sesion("ana@correo.cl", "Mala#Clave1")
        with self.assertRaises(ErrorAutenticacion) as error:
            self.auth.iniciar_sesion("ana@correo.cl", CLAVE)  # clave correcta, pero bloqueada
        self.assertIn("bloqueada", str(error.exception))
        # Se simula que pasó el tiempo de bloqueo.
        usuario = self.repo_usuarios.buscar_por_correo("ana@correo.cl")
        usuario.bloqueado_hasta = datetime.now() - timedelta(seconds=1)
        self.repo_usuarios.actualizar_estado_acceso(usuario)
        self.assertIsNotNone(self.auth.iniciar_sesion("ana@correo.cl", CLAVE))

    def test_inyeccion_sql_no_autentica(self):
        with self.assertRaises(ErrorAutenticacion):
            self.auth.iniciar_sesion("' OR '1'='1", "' OR '1'='1")

    def test_cambio_de_password(self):
        nueva = "Nueva#Clave2"
        self.auth.cambiar_password(self.cliente, CLAVE, nueva, nueva)
        self.assertIsNotNone(self.auth.iniciar_sesion("ana@correo.cl", nueva))
        with self.assertRaises(ErrorAutenticacion):
            self.auth.iniciar_sesion("ana@correo.cl", CLAVE)

    def test_cliente_no_puede_administrar_destinos(self):
        with self.assertRaises(ErrorPermiso):
            self.destinos.registrar(self.cliente, "Lima", "Perú", "", 100000)

    # ---------------------------------------------------------------- negocio
    def test_costo_del_paquete_suma_destinos_y_adicional(self):
        self.assertEqual(self.paquete.calcular_costo(), 300000 + 500000 + 100000)

    def test_previsualizar_paquete_no_guarda_hasta_confirmar(self):
        hoy = date.today()
        borrador = self.paquetes.previsualizar(self.admin, "Norte Grande", hoy + timedelta(days=20),
                                               hoy + timedelta(days=25), 8, 0, [self.d1.id])
        self.assertIsNone(borrador.id)
        self.assertEqual(len(self.paquetes.listar()), 1)  # solo el paquete del setUp
        self.paquetes.guardar(self.admin, borrador)
        self.assertIsNotNone(borrador.id)
        self.assertEqual(len(self.paquetes.listar()), 2)

    def test_crud_destino(self):
        destino = self.destinos.registrar(self.admin, "Lima", "Perú", "Capital", 150000)
        self.destinos.modificar(self.admin, destino.id, costo_base="180000")
        self.assertEqual(self.destinos.obtener(destino.id).costo_base, 180000)
        self.destinos.eliminar(self.admin, destino.id)
        with self.assertRaises(ErrorNegocio):
            self.destinos.obtener(destino.id)

    def test_no_elimina_destino_usado_en_paquete(self):
        with self.assertRaises(ErrorNegocio):
            self.destinos.eliminar(self.admin, self.d1.id)

    def test_paquete_con_fechas_invertidas_es_rechazado(self):
        hoy = date.today()
        with self.assertRaises(ErrorValidacion):
            self.paquetes.crear(self.admin, "Malo", hoy + timedelta(days=9),
                                hoy + timedelta(days=5), 5, 0, [self.d1.id])

    def test_reserva_calcula_monto_y_descuenta_cupos(self):
        reserva = self.reservas.reservar(self.cliente, self.paquete.id, 2)
        self.assertEqual(reserva.monto_total, 900000 * 2)
        self.assertEqual(self.paquetes.cupos_disponibles(self.paquete), 3)
        self.assertEqual(len(self.reservas.historial(self.cliente)), 1)

    def test_no_permite_sobreventa(self):
        self.reservas.reservar(self.cliente, self.paquete.id, 4)
        with self.assertRaises(ErrorNegocio):
            self.reservas.reservar(self.cliente, self.paquete.id, 2)

    def test_cancelar_libera_cupos_y_protege_reservas_ajenas(self):
        reserva = self.reservas.reservar(self.cliente, self.paquete.id, 5)
        otro = self.auth.registrar_usuario("Otro", "otro@correo.cl", CLAVE, CLAVE)
        with self.assertRaises(ErrorNegocio):
            self.reservas.cancelar(otro, reserva.id)
        self.reservas.cancelar(self.cliente, reserva.id)
        self.assertEqual(self.paquetes.cupos_disponibles(self.paquete), 5)

    def test_no_elimina_paquete_con_reservas(self):
        self.reservas.reservar(self.cliente, self.paquete.id, 1)
        with self.assertRaises(ErrorNegocio):
            self.paquetes.eliminar(self.admin, self.paquete.id)


if __name__ == "__main__":
    unittest.main(verbosity=2)
