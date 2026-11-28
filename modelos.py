"""Clases del dominio (modelo UML): Usuario, Destino, PaqueteTuristico y Reserva."""

from datetime import date, datetime

from errores import ErrorNegocio, ErrorValidacion
from validaciones import Validador


class Usuario:
    """Persona que accede al sistema. Nunca guarda la contraseña en texto plano."""

    ROL_ADMIN = "admin"
    ROL_CLIENTE = "cliente"

    def __init__(self, nombre, correo, password_hash, rol=ROL_CLIENTE,
                 id_usuario=None, intentos_fallidos=0, bloqueado_hasta=None):
        if rol not in (self.ROL_ADMIN, self.ROL_CLIENTE):
            raise ErrorValidacion("Rol de usuario no válido.")
        self.id = id_usuario
        self.nombre = Validador.texto(nombre, "Nombre", 2, 80)
        self.correo = Validador.correo(correo)
        self.rol = rol
        self.intentos_fallidos = intentos_fallidos
        self.bloqueado_hasta = bloqueado_hasta  # datetime o None
        self._password_hash = password_hash

    @property
    def password_hash(self):
        return self._password_hash

    def actualizar_hash(self, nuevo_hash):
        self._password_hash = nuevo_hash

    def es_administrador(self):
        return self.rol == self.ROL_ADMIN

    def esta_bloqueado(self, ahora=None):
        ahora = ahora or datetime.now()
        return self.bloqueado_hasta is not None and ahora < self.bloqueado_hasta

    def __repr__(self):
        # No se incluye el hash para que no aparezca en registros ni depuración.
        return f"Usuario(id={self.id}, correo={self.correo!r}, rol={self.rol!r})"


class Destino:
    """Lugar turístico que puede formar parte de uno o varios paquetes."""

    def __init__(self, nombre, pais, descripcion, costo_base, id_destino=None):
        self.id = id_destino
        self.nombre = nombre
        self.pais = pais
        self.descripcion = descripcion
        self.costo_base = costo_base

    @property
    def nombre(self):
        return self._nombre

    @nombre.setter
    def nombre(self, valor):
        self._nombre = Validador.texto(valor, "Nombre del destino", 2, 60)

    @property
    def pais(self):
        return self._pais

    @pais.setter
    def pais(self, valor):
        self._pais = Validador.texto(valor, "País", 2, 60)

    @property
    def descripcion(self):
        return self._descripcion

    @descripcion.setter
    def descripcion(self, valor):
        self._descripcion = Validador.texto(valor, "Descripción", 0, 300, obligatorio=False)

    @property
    def costo_base(self):
        return self._costo_base

    @costo_base.setter
    def costo_base(self, valor):
        self._costo_base = Validador.monto(valor, "Costo base")

    def __str__(self):
        return f"{self.nombre} ({self.pais})"


class PaqueteTuristico:
    """Combina uno o más destinos con fechas, cupos y costos asociados."""

    def __init__(self, nombre, fecha_inicio, fecha_fin, cupos_totales,
                 costo_adicional=0, destinos=None, id_paquete=None):
        self.id = id_paquete
        self.nombre = Validador.texto(nombre, "Nombre del paquete", 3, 80)
        self.fecha_inicio = Validador.fecha(fecha_inicio, "Fecha de inicio")
        self.fecha_fin = Validador.fecha(fecha_fin, "Fecha de término")
        if self.fecha_fin < self.fecha_inicio:
            raise ErrorValidacion("La fecha de término no puede ser anterior a la de inicio.")
        self.cupos_totales = Validador.entero(cupos_totales, "Cupos totales", 1, 500)
        # Costos asociados no ligados a un destino (traslados, seguro, guía).
        self.costo_adicional = Validador.monto(costo_adicional, "Costo adicional", minimo=0)
        self._destinos = []
        for destino in destinos or []:
            self.agregar_destino(destino)

    @property
    def destinos(self):
        return list(self._destinos)  # copia: el exterior no modifica la lista interna

    def agregar_destino(self, destino):
        if any(d.id == destino.id for d in self._destinos):
            raise ErrorValidacion(f"El destino '{destino.nombre}' ya está en el paquete.")
        self._destinos.append(destino)

    def quitar_destino(self, id_destino):
        self._destinos = [d for d in self._destinos if d.id != id_destino]

    def calcular_costo(self):
        """Costo por persona = suma de costos base de los destinos + costo adicional."""
        return sum(d.costo_base for d in self._destinos) + self.costo_adicional

    def duracion_dias(self):
        return (self.fecha_fin - self.fecha_inicio).days + 1

    def esta_vigente(self, hoy=None):
        """Un paquete se puede reservar solo si aún no comienza."""
        return self.fecha_inicio > (hoy or date.today())

    def validar_para_guardar(self):
        if not self._destinos:
            raise ErrorValidacion("El paquete debe incluir al menos un destino.")


class Reserva:
    """Reserva de un paquete realizada por un cliente."""

    CONFIRMADA = "CONFIRMADA"
    CANCELADA = "CANCELADA"

    def __init__(self, id_usuario, id_paquete, cantidad_personas, monto_total,
                 fecha_reserva=None, estado=CONFIRMADA, id_reserva=None,
                 nombre_paquete="", fecha_viaje=None, correo_cliente=""):
        self.id = id_reserva
        self.id_usuario = id_usuario
        self.id_paquete = id_paquete
        self.cantidad_personas = Validador.entero(cantidad_personas, "Cantidad de personas", 1, 20)
        self.monto_total = monto_total
        self.fecha_reserva = fecha_reserva or datetime.now().replace(microsecond=0)
        self.estado = estado
        # Datos de apoyo para mostrar el historial.
        self.nombre_paquete = nombre_paquete
        self.fecha_viaje = fecha_viaje
        self.correo_cliente = correo_cliente

    @staticmethod
    def calcular_monto(paquete, cantidad_personas):
        return paquete.calcular_costo() * cantidad_personas

    def esta_activa(self):
        return self.estado == self.CONFIRMADA

    def cancelar(self):
        if not self.esta_activa():
            raise ErrorNegocio("La reserva ya se encuentra cancelada.")
        self.estado = self.CANCELADA
