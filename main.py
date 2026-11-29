"""Punto de entrada del sistema Viajes Aventura.

Instalar dependencias:  pip install bcrypt flask
Ejecutar con:           python main.py   (API REST: python api.py)
(En Windows también se puede hacer doble clic en iniciar.bat)
"""

import logging
import sys
from datetime import date, timedelta
from pathlib import Path

try:
    import bcrypt  # noqa: F401  (se comprueba antes de cargar el resto del sistema)
except ImportError:
    sys.exit("Falta la librería bcrypt. Instálela con:  pip install bcrypt\n"
             "(o haga doble clic en iniciar.bat, que la instala automáticamente)")

from database import BaseDatos
from errores import ErrorNegocio, ErrorValidacion
from menu import AplicacionConsola, leer, leer_password, titulo
from modelos import Usuario
from repositorios import (DestinoRepositorio, PaqueteRepositorio,
                          ReservaRepositorio, UsuarioRepositorio)
from seguridad import Autenticacion
from servicios import GestionDestinos, GestionPaquetes, GestionReservas

CARPETA_DATOS = Path(__file__).resolve().parent / "datos"
RUTA_BD = CARPETA_DATOS / "viajes_aventura.db"
RUTA_LOG = CARPETA_DATOS / "eventos.log"


def configurar_registro():
    CARPETA_DATOS.mkdir(exist_ok=True)
    logging.basicConfig(
        filename=RUTA_LOG, encoding="utf-8", level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def crear_administrador_inicial(auth):
    """Primera ejecución: se crea el administrador (no hay credenciales en el código)."""
    titulo("CONFIGURACIÓN INICIAL")
    print("No existe un administrador. Cree la cuenta de administración.")
    while True:
        try:
            nombre = leer("Nombre: ")
            correo = leer("Correo: ")
            password = leer_password("Contraseña: ")
            confirmacion = leer_password("Repita la contraseña: ")
            return auth.registrar_usuario(nombre, correo, password, confirmacion,
                                          rol=Usuario.ROL_ADMIN)
        except ErrorValidacion as error:
            print(f"[!] {error}")


def cargar_datos_demo(admin, destinos, paquetes):
    """Carga destinos y paquetes de ejemplo con fechas futuras."""
    datos = [
        ("Torres del Paine", "Chile", "Trekking y glaciares", 450000),
        ("San Pedro de Atacama", "Chile", "Desierto, géiseres y lagunas", 320000),
        ("Isla de Pascua", "Chile", "Moáis y cultura Rapa Nui", 690000),
        ("Cusco", "Perú", "Ciudad imperial inca", 380000),
        ("Machu Picchu", "Perú", "Santuario histórico", 520000),
        ("Bariloche", "Argentina", "Lagos y centros de esquí", 410000),
    ]
    ids = [destinos.registrar(admin, *d).id for d in datos]
    hoy = date.today()
    paquetes.crear(admin, "Patagonia y Desierto", hoy + timedelta(days=30),
                   hoy + timedelta(days=39), 20, 150000, [ids[0], ids[1]])
    paquetes.crear(admin, "Ruta Inca", hoy + timedelta(days=45),
                   hoy + timedelta(days=52), 15, 120000, [ids[3], ids[4]])
    paquetes.crear(admin, "Rapa Nui Express", hoy + timedelta(days=60),
                   hoy + timedelta(days=64), 10, 0, [ids[2]])


def main():
    if sys.version_info < (3, 10):
        sys.exit("Se requiere Python 3.10 o superior.")
    configurar_registro()

    bd = BaseDatos(RUTA_BD)
    bd.inicializar()

    repo_usuarios = UsuarioRepositorio(bd)
    auth = Autenticacion(repo_usuarios)
    destinos = GestionDestinos(DestinoRepositorio(bd))
    paquetes = GestionPaquetes(PaqueteRepositorio(bd), destinos)
    reservas = GestionReservas(ReservaRepositorio(bd), paquetes)

    if not repo_usuarios.existe_administrador():
        admin = crear_administrador_inicial(auth)
        print("[OK] Administrador creado.")
        if not destinos.listar() and leer("¿Cargar datos de ejemplo? (s/n): ").lower() == "s":
            try:
                cargar_datos_demo(admin, destinos, paquetes)
                print("[OK] Datos de ejemplo cargados.")
            except (ErrorValidacion, ErrorNegocio) as error:
                print(f"[!] No se cargaron los datos de ejemplo: {error}")

    try:
        AplicacionConsola(auth, destinos, paquetes, reservas).iniciar()
    except (KeyboardInterrupt, EOFError):
        print("\n\nPrograma finalizado por el usuario.")


if __name__ == "__main__":
    main()
