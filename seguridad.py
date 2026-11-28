"""Acceso seguro: hash de contraseñas con bcrypt, autenticación y autorización.

Basado en la clase Autenticacion vista en clases, con estas mejoras:
- Los usuarios e intentos fallidos se guardan en la base de datos (no en memoria).
- La contraseña se protege con bcrypt (librería oficial de PyPI) en lugar de un
  hash propio con Salt: bcrypt genera el Salt y aplica un factor de costo.
- El bloqueo por intentos fallidos es temporal (5 minutos) y no permanente.
- Un correo inexistente y una contraseña incorrecta reciben el mismo mensaje,
  para no revelar qué correos están registrados.
- Se registran eventos de seguridad en un log, nunca las contraseñas.
"""

import logging
from datetime import datetime, timedelta

import bcrypt

from errores import ErrorAutenticacion, ErrorPermiso, ErrorValidacion
from modelos import Usuario
from validaciones import Validador

registro = logging.getLogger("viajes_aventura.seguridad")


class GestorPassword:
    """Envuelve bcrypt para generar y verificar hashes de contraseñas."""

    rondas = 12  # factor de costo: 2^12 iteraciones (se reduce solo en pruebas)

    @classmethod
    def generar_hash(cls, password):
        salt = bcrypt.gensalt(rounds=cls.rondas)
        return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")

    @staticmethod
    def verificar(password, hash_guardado):
        """Comparación en tiempo constante realizada internamente por bcrypt."""
        try:
            return bcrypt.checkpw(password.encode("utf-8"), hash_guardado.encode("utf-8"))
        except (ValueError, TypeError, AttributeError):
            return False


class Autenticacion:
    """Administra el registro, el inicio de sesión y el cambio de contraseña."""

    MAX_INTENTOS = 3
    MINUTOS_BLOQUEO = 5
    MENSAJE_GENERICO = "Correo o contraseña incorrectos."

    def __init__(self, repo_usuarios):
        self._repo = repo_usuarios
        self._hash_senuelo = None

    def registrar_usuario(self, nombre, correo, password, confirmacion, rol=Usuario.ROL_CLIENTE):
        correo = Validador.correo(correo)
        Validador.password(password)
        if password != confirmacion:
            raise ErrorValidacion("Las contraseñas no coinciden.")
        if self._repo.buscar_por_correo(correo) is not None:
            raise ErrorValidacion("El correo ya se encuentra registrado.")

        usuario = Usuario(nombre, correo, GestorPassword.generar_hash(password), rol)
        usuario.id = self._repo.crear(usuario)
        registro.info("Registro de usuario id=%s rol=%s", usuario.id, usuario.rol)
        return usuario

    def iniciar_sesion(self, correo, password):
        """Devuelve el Usuario si las credenciales son válidas; si no, lanza ErrorAutenticacion."""
        try:
            correo = Validador.correo(correo)
        except ErrorValidacion:
            raise ErrorAutenticacion(self.MENSAJE_GENERICO) from None

        usuario = self._repo.buscar_por_correo(correo)
        if usuario is None:
            # Se verifica contra un hash señuelo para que la respuesta tarde lo mismo
            # exista o no el correo (evita enumeración de usuarios por tiempo).
            GestorPassword.verificar(password, self._obtener_hash_senuelo())
            registro.warning("Intento de acceso con correo no registrado")
            raise ErrorAutenticacion(self.MENSAJE_GENERICO)

        ahora = datetime.now()
        if usuario.esta_bloqueado(ahora):
            minutos = int((usuario.bloqueado_hasta - ahora).total_seconds() // 60) + 1
            registro.warning("Acceso rechazado a cuenta bloqueada id=%s", usuario.id)
            raise ErrorAutenticacion(
                f"Cuenta bloqueada temporalmente. Intente nuevamente en {minutos} minuto(s)."
            )
        if usuario.bloqueado_hasta is not None:  # el bloqueo anterior ya venció
            usuario.bloqueado_hasta = None
            usuario.intentos_fallidos = 0

        if GestorPassword.verificar(password, usuario.password_hash):
            usuario.intentos_fallidos = 0
            self._repo.actualizar_estado_acceso(usuario)
            registro.info("Inicio de sesión exitoso id=%s", usuario.id)
            return usuario

        usuario.intentos_fallidos += 1
        if usuario.intentos_fallidos >= self.MAX_INTENTOS:
            usuario.intentos_fallidos = 0
            usuario.bloqueado_hasta = ahora + timedelta(minutes=self.MINUTOS_BLOQUEO)
            self._repo.actualizar_estado_acceso(usuario)
            registro.warning("Cuenta bloqueada por intentos fallidos id=%s", usuario.id)
            raise ErrorAutenticacion(
                f"Se alcanzó el máximo de {self.MAX_INTENTOS} intentos. "
                f"Cuenta bloqueada por {self.MINUTOS_BLOQUEO} minutos."
            )
        self._repo.actualizar_estado_acceso(usuario)
        registro.warning("Contraseña incorrecta id=%s intento=%s", usuario.id, usuario.intentos_fallidos)
        raise ErrorAutenticacion(self.MENSAJE_GENERICO)

    def cambiar_password(self, usuario, password_actual, nueva_password, confirmacion):
        if usuario is None:
            raise ErrorPermiso("Debe iniciar sesión primero.")
        if not GestorPassword.verificar(password_actual, usuario.password_hash):
            raise ErrorAutenticacion("La contraseña actual es incorrecta.")
        Validador.password(nueva_password)
        if nueva_password != confirmacion:
            raise ErrorValidacion("Las contraseñas no coinciden.")
        if GestorPassword.verificar(nueva_password, usuario.password_hash):
            raise ErrorValidacion("La nueva contraseña debe ser distinta de la actual.")

        nuevo_hash = GestorPassword.generar_hash(nueva_password)  # nuevo Salt
        self._repo.actualizar_password(usuario.id, nuevo_hash)
        usuario.actualizar_hash(nuevo_hash)
        registro.info("Cambio de contraseña id=%s", usuario.id)

    def _obtener_hash_senuelo(self):
        if self._hash_senuelo is None:
            self._hash_senuelo = GestorPassword.generar_hash("Senuelo#NoValido1")
        return self._hash_senuelo


def requerir_sesion(usuario):
    if usuario is None:
        raise ErrorPermiso("Debe iniciar sesión para realizar esta acción.")


def requerir_administrador(usuario):
    """Control de acceso por rol (se verifica en la lógica, no solo en el menú)."""
    requerir_sesion(usuario)
    if not usuario.es_administrador():
        registro.warning("Acción de administrador denegada a id=%s", usuario.id)
        raise ErrorPermiso("Acción permitida solo para administradores.")
