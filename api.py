"""API REST del sistema Viajes Aventura (Flask).

Expone por HTTP los mismos servicios que usa la aplicación de consola, de modo
que ambas interfaces comparten las reglas de negocio, la seguridad y la base de
datos. La API solo traduce: recibe JSON, llama al servicio y responde JSON.

Ejecutar con:   python api.py        (escucha en http://127.0.0.1:5000/api)

Autenticación: POST /api/sesion entrega un token que se envía en cada petición
protegida con la cabecera  Authorization: Bearer <token>.
"""

import hashlib
import logging
import secrets
import sqlite3
import sys
from datetime import datetime, timedelta
from functools import wraps
from pathlib import Path

try:
    from flask import Flask, g, jsonify, request
except ImportError:
    sys.exit("Falta la librería Flask. Instálela con:  pip install flask\n"
             "(o haga doble clic en iniciar_api.bat, que la instala automáticamente)")

from database import BaseDatos
from errores import (ErrorAutenticacion, ErrorNegocio, ErrorNoEncontrado,
                     ErrorPermiso, ErrorValidacion)
from repositorios import (DestinoRepositorio, PaqueteRepositorio,
                          ReservaRepositorio, UsuarioRepositorio)
from seguridad import Autenticacion
from servicios import GestionDestinos, GestionPaquetes, GestionReservas
from validaciones import Validador

registro = logging.getLogger("viajes_aventura.api")

RUTA_BD = Path(__file__).resolve().parent / "datos" / "viajes_aventura.db"


class GestorSesiones:
    """Tokens de sesión con vencimiento.

    El token se entrega una sola vez al cliente; en memoria solo se guarda su
    hash SHA-256, de modo que un volcado de memoria no permite reutilizarlo.
    """

    MINUTOS_VIGENCIA = 30

    def __init__(self):
        self._sesiones = {}  # hash del token -> (correo, vence)

    @staticmethod
    def _huella(token):
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    def crear(self, usuario):
        token = secrets.token_urlsafe(32)
        vence = datetime.now() + timedelta(minutes=self.MINUTOS_VIGENCIA)
        self._sesiones[self._huella(token)] = (usuario.correo, vence)
        return token, vence

    def correo_de(self, token):
        huella = self._huella(token)
        datos = self._sesiones.get(huella)
        if datos is None:
            return None
        correo, vence = datos
        if datetime.now() >= vence:
            del self._sesiones[huella]
            return None
        return correo

    def cerrar(self, token):
        self._sesiones.pop(self._huella(token), None)


# ------------------------------------------------------------------ conversión a JSON
def destino_json(d):
    return {"id": d.id, "nombre": d.nombre, "pais": d.pais,
            "descripcion": d.descripcion, "costo_base": d.costo_base}


def paquete_json(p, cupos_disponibles=None):
    datos = {
        "id": p.id, "nombre": p.nombre,
        "fecha_inicio": p.fecha_inicio.isoformat(), "fecha_fin": p.fecha_fin.isoformat(),
        "duracion_dias": p.duracion_dias(), "cupos_totales": p.cupos_totales,
        "costo_adicional": p.costo_adicional, "precio_por_persona": p.calcular_costo(),
        "destinos": [destino_json(d) for d in p.destinos],
    }
    if cupos_disponibles is not None:
        datos["cupos_disponibles"] = cupos_disponibles
    return datos


def reserva_json(r):
    return {
        "id": r.id, "id_paquete": r.id_paquete, "paquete": r.nombre_paquete,
        "fecha_viaje": r.fecha_viaje.isoformat() if r.fecha_viaje else None,
        "cantidad_personas": r.cantidad_personas, "monto_total": r.monto_total,
        "estado": r.estado, "fecha_reserva": r.fecha_reserva.isoformat(sep=" "),
        "cliente": r.correo_cliente,
    }


def usuario_json(u):
    # Nunca se incluye el hash de la contraseña.
    return {"id": u.id, "nombre": u.nombre, "correo": u.correo, "rol": u.rol}


# ------------------------------------------------------------------ aplicación
def crear_app(ruta_bd=RUTA_BD):
    """Crea la aplicación Flask conectada a la base de datos indicada."""
    bd = BaseDatos(ruta_bd)
    bd.inicializar()
    repo_usuarios = UsuarioRepositorio(bd)
    auth = Autenticacion(repo_usuarios)
    destinos = GestionDestinos(DestinoRepositorio(bd))
    paquetes = GestionPaquetes(PaqueteRepositorio(bd), destinos)
    reservas = GestionReservas(ReservaRepositorio(bd), paquetes)
    sesiones = GestorSesiones()

    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 16 * 1024  # rechaza cuerpos de más de 16 KB
    app.json.ensure_ascii = False
    app.json.sort_keys = False

    # ---------------------------------------------------------- utilidades
    def cuerpo():
        """Devuelve el JSON del cuerpo como diccionario (o lanza ErrorValidacion)."""
        datos = request.get_json(silent=True)
        if not isinstance(datos, dict):
            raise ErrorValidacion("El cuerpo debe ser un objeto JSON.")
        return datos

    def token_de_la_peticion():
        cabecera = request.headers.get("Authorization", "")
        tipo, _, token = cabecera.partition(" ")
        return token.strip() if tipo.lower() == "bearer" and token.strip() else None

    def requiere_sesion(funcion):
        """Decorador: exige un token válido y deja el usuario en g.usuario."""
        @wraps(funcion)
        def envoltura(*args, **kwargs):
            token = token_de_la_peticion()
            correo = sesiones.correo_de(token) if token else None
            usuario = repo_usuarios.buscar_por_correo(correo) if correo else None
            if usuario is None:
                raise ErrorAutenticacion("Sesión no válida o vencida. Inicie sesión nuevamente.")
            g.usuario, g.token = usuario, token
            return funcion(*args, **kwargs)
        return envoltura

    # ---------------------------------------------------------- manejo de errores
    # Cada excepción propia se traduce a un código HTTP con un mensaje claro;
    # los errores inesperados se registran y no exponen detalles internos.
    def responder_error(codigo):
        return lambda error: (jsonify(error=str(error)), codigo)

    app.register_error_handler(ErrorValidacion, responder_error(400))
    app.register_error_handler(ErrorAutenticacion, responder_error(401))
    app.register_error_handler(ErrorPermiso, responder_error(403))
    app.register_error_handler(ErrorNoEncontrado, responder_error(404))
    app.register_error_handler(ErrorNegocio, responder_error(409))

    @app.errorhandler(404)
    def no_existe(_):
        return jsonify(error="Ruta no encontrada."), 404

    @app.errorhandler(405)
    def metodo_no_permitido(_):
        return jsonify(error="Método HTTP no permitido para esta ruta."), 405

    @app.errorhandler(413)
    def demasiado_grande(_):
        return jsonify(error="La petición es demasiado grande."), 413

    @app.errorhandler(sqlite3.Error)
    def error_bd(_):
        registro.exception("Error de base de datos en la API")
        return jsonify(error="No fue posible completar la operación con la base de datos."), 500

    @app.errorhandler(Exception)
    def error_inesperado(error):
        if hasattr(error, "code") and hasattr(error, "description"):  # error HTTP de Flask
            return jsonify(error=error.description), error.code
        registro.exception("Error inesperado en la API")
        return jsonify(error="Ocurrió un error inesperado."), 500

    @app.after_request
    def cabeceras_seguras(respuesta):
        respuesta.headers["X-Content-Type-Options"] = "nosniff"
        respuesta.headers["Cache-Control"] = "no-store"
        return respuesta

    # ---------------------------------------------------------- usuarios y sesión
    @app.post("/api/usuarios")
    def registrar_cliente():
        d = cuerpo()
        usuario = auth.registrar_usuario(d.get("nombre"), d.get("correo"),
                                         d.get("password"), d.get("confirmacion"))
        return jsonify(usuario_json(usuario)), 201

    @app.post("/api/sesion")
    def iniciar_sesion():
        d = cuerpo()
        usuario = auth.iniciar_sesion(d.get("correo"), d.get("password") or "")
        token, vence = sesiones.crear(usuario)
        return jsonify(token=token, vence=vence.isoformat(timespec="seconds"),
                       usuario=usuario_json(usuario)), 201

    @app.delete("/api/sesion")
    @requiere_sesion
    def cerrar_sesion():
        sesiones.cerrar(g.token)
        return "", 204

    @app.put("/api/sesion/password")
    @requiere_sesion
    def cambiar_password():
        d = cuerpo()
        auth.cambiar_password(g.usuario, d.get("actual") or "", d.get("nueva") or "",
                              d.get("confirmacion") or "")
        return jsonify(mensaje="Contraseña actualizada."), 200

    # ---------------------------------------------------------- destinos
    @app.get("/api/destinos")
    def listar_destinos():
        return jsonify([destino_json(d) for d in destinos.listar()])

    @app.get("/api/destinos/<int:id_destino>")
    def ver_destino(id_destino):
        return jsonify(destino_json(destinos.obtener(id_destino)))

    @app.post("/api/destinos")
    @requiere_sesion
    def crear_destino():
        d = cuerpo()
        destino = destinos.registrar(g.usuario, d.get("nombre"), d.get("pais"),
                                     d.get("descripcion", ""), d.get("costo_base"))
        return jsonify(destino_json(destino)), 201

    @app.put("/api/destinos/<int:id_destino>")
    @requiere_sesion
    def modificar_destino(id_destino):
        d = cuerpo()
        destino = destinos.modificar(g.usuario, id_destino, d.get("nombre", ""), d.get("pais", ""),
                                     d.get("descripcion", ""), d.get("costo_base", ""))
        return jsonify(destino_json(destino))

    @app.delete("/api/destinos/<int:id_destino>")
    @requiere_sesion
    def eliminar_destino(id_destino):
        destinos.eliminar(g.usuario, id_destino)
        return "", 204

    # ---------------------------------------------------------- paquetes
    @app.get("/api/paquetes")
    def listar_paquetes():
        solo_disponibles = request.args.get("disponibles", "").lower() in ("1", "true", "si", "sí")
        return jsonify([paquete_json(p, c) for p, c in paquetes.listar(solo_disponibles)])

    @app.get("/api/paquetes/<int:id_paquete>")
    def ver_paquete(id_paquete):
        paquete = paquetes.obtener(id_paquete)
        return jsonify(paquete_json(paquete, paquetes.cupos_disponibles(paquete)))

    @app.get("/api/paquetes/<int:id_paquete>/cotizacion")
    def cotizar_reserva(id_paquete):
        """Monto total para N personas, sin reservar (paso «Calcular monto» del BPMN)."""
        personas = Validador.entero(request.args.get("personas", 1), "Cantidad de personas",
                                    1, GestionReservas.MAX_PERSONAS)
        paquete, monto, disponibles = reservas.cotizar(id_paquete, personas)
        return jsonify(id_paquete=paquete.id, personas=personas,
                       monto_total=monto, cupos_disponibles=disponibles)

    def datos_paquete(d, parcial=False):
        ids = d.get("destinos")
        if ids is not None and (not isinstance(ids, list) or not ids):
            raise ErrorValidacion("«destinos» debe ser una lista con al menos un ID.")
        vacio = "" if parcial else None
        return dict(nombre=d.get("nombre", vacio), fecha_inicio=d.get("fecha_inicio", vacio),
                    fecha_fin=d.get("fecha_fin", vacio), cupos=d.get("cupos", vacio),
                    costo_adicional=d.get("costo_adicional", "" if parcial else 0),
                    ids_destinos=ids)

    @app.post("/api/paquetes")
    @requiere_sesion
    def crear_paquete():
        datos = datos_paquete(cuerpo())
        if datos["ids_destinos"] is None:
            raise ErrorValidacion("Debe indicar la lista «destinos».")
        paquete = paquetes.crear(g.usuario, **datos)
        return jsonify(paquete_json(paquete, paquete.cupos_totales)), 201

    @app.put("/api/paquetes/<int:id_paquete>")
    @requiere_sesion
    def modificar_paquete(id_paquete):
        datos = datos_paquete(cuerpo(), parcial=True)
        paquete = paquetes.modificar(g.usuario, id_paquete, **datos)
        return jsonify(paquete_json(paquete, paquetes.cupos_disponibles(paquete)))

    @app.delete("/api/paquetes/<int:id_paquete>")
    @requiere_sesion
    def eliminar_paquete(id_paquete):
        paquetes.eliminar(g.usuario, id_paquete)
        return "", 204

    # ---------------------------------------------------------- reservas
    @app.get("/api/reservas")
    @requiere_sesion
    def historial_reservas():
        return jsonify([reserva_json(r) for r in reservas.historial(g.usuario)])

    @app.post("/api/reservas")
    @requiere_sesion
    def crear_reserva():
        d = cuerpo()
        reserva = reservas.reservar(g.usuario, d.get("id_paquete"), d.get("cantidad_personas"))
        return jsonify(reserva_json(reserva)), 201

    @app.put("/api/reservas/<int:id_reserva>/cancelar")
    @requiere_sesion
    def cancelar_reserva(id_reserva):
        return jsonify(reserva_json(reservas.cancelar(g.usuario, id_reserva)))

    return app


if __name__ == "__main__":
    RUTA_BD.parent.mkdir(exist_ok=True)
    logging.basicConfig(filename=RUTA_BD.parent / "eventos.log", encoding="utf-8", level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    aplicacion = crear_app()
    if not UsuarioRepositorio(BaseDatos(RUTA_BD)).existe_administrador():
        print("Aviso: aún no hay administrador. Ejecute primero  python main.py  para crearlo.")
    print("API de Viajes Aventura en http://127.0.0.1:5000/api  (Ctrl+C para detener)")
    # Solo escucha en el propio equipo y sin modo depuración (no expone trazas).
    aplicacion.run(host="127.0.0.1", port=5000, debug=False)
