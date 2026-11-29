"""Excepciones propias del sistema Viajes Aventura.

Separar los tipos de error permite que la interfaz muestre mensajes
claros al usuario sin exponer detalles internos (trazas, SQL, etc.).
"""


class ErrorValidacion(ValueError):
    """Un dato ingresado no cumple las reglas de formato o rango."""


class ErrorNegocio(Exception):
    """Una operación viola una regla del negocio (sin cupos, duplicado, etc.)."""


class ErrorAutenticacion(Exception):
    """Credenciales inválidas o cuenta bloqueada."""


class ErrorPermiso(Exception):
    """El usuario no tiene el rol necesario para la acción solicitada."""


class ErrorNoEncontrado(ErrorNegocio):
    """El recurso solicitado (destino, paquete o reserva) no existe."""
