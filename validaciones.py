"""Validación centralizada de los datos que ingresa el usuario.

Todas las entradas pasan por esta clase antes de llegar al modelo o a la
base de datos (principio de "validar en el borde").
"""

import re
from datetime import date, datetime

from errores import ErrorValidacion


class Validador:
    """Reúne reglas de validación reutilizables (métodos de clase)."""

    _PATRON_CORREO = re.compile(
        r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$"
    )
    # Letras (incluye tildes y ñ por \w), números, espacios y puntuación común.
    _PATRON_TEXTO = re.compile(r"^[\w\s.,;:()'\"/&!?¿¡#-]+$")
    _ESPECIALES = re.compile(r"[^A-Za-z0-9]")

    PASSWORD_MIN = 8
    PASSWORD_MAX_BYTES = 72  # límite de bcrypt

    @classmethod
    def texto(cls, valor, campo, minimo=1, maximo=100, obligatorio=True):
        """Normaliza espacios y valida largo y caracteres permitidos."""
        valor = " ".join(str(valor if valor is not None else "").split())
        if not valor and not obligatorio:
            return ""
        if len(valor) < minimo:
            raise ErrorValidacion(f"{campo} debe tener al menos {minimo} caracteres.")
        if len(valor) > maximo:
            raise ErrorValidacion(f"{campo} no puede superar los {maximo} caracteres.")
        if not cls._PATRON_TEXTO.match(valor):
            raise ErrorValidacion(f"{campo} contiene caracteres no permitidos.")
        return valor

    @classmethod
    def correo(cls, valor):
        valor = str(valor if valor is not None else "").strip().lower()
        if len(valor) > 254 or not cls._PATRON_CORREO.match(valor):
            raise ErrorValidacion("El correo electrónico no tiene un formato válido.")
        return valor

    @classmethod
    def password(cls, valor):
        """Exige una contraseña robusta. Lanza un único error con todas las faltas."""
        valor = valor if isinstance(valor, str) else ""
        faltas = []
        if len(valor) < cls.PASSWORD_MIN:
            faltas.append(f"al menos {cls.PASSWORD_MIN} caracteres")
        if len(valor.encode("utf-8")) > cls.PASSWORD_MAX_BYTES:
            faltas.append(f"como máximo {cls.PASSWORD_MAX_BYTES} bytes")
        if not re.search(r"[A-Z]", valor):
            faltas.append("una letra mayúscula")
        if not re.search(r"[a-z]", valor):
            faltas.append("una letra minúscula")
        if not re.search(r"\d", valor):
            faltas.append("un número")
        if not cls._ESPECIALES.search(valor):
            faltas.append("un carácter especial")
        if valor != valor.strip():
            faltas.append("sin espacios al inicio ni al final")
        if faltas:
            raise ErrorValidacion("La contraseña debe tener: " + ", ".join(faltas) + ".")
        return valor

    @staticmethod
    def entero(valor, campo, minimo, maximo):
        try:
            numero = int(str(valor).strip().replace(".", ""))
        except (TypeError, ValueError):
            raise ErrorValidacion(f"{campo} debe ser un número entero.") from None
        if not minimo <= numero <= maximo:
            raise ErrorValidacion(f"{campo} debe estar entre {minimo} y {maximo}.")
        return numero

    @classmethod
    def monto(cls, valor, campo, minimo=1):
        """Montos en pesos chilenos (enteros, sin decimales)."""
        return cls.entero(valor, campo, minimo, 100_000_000)

    @staticmethod
    def fecha(valor, campo):
        if isinstance(valor, datetime):
            return valor.date()
        if isinstance(valor, date):
            return valor
        try:
            return datetime.strptime(str(valor).strip(), "%Y-%m-%d").date()
        except ValueError:
            raise ErrorValidacion(f"{campo} debe tener el formato AAAA-MM-DD.") from None

    @classmethod
    def lista_ids(cls, valor, campo="Destinos"):
        """Convierte '1, 3, 4' en [1, 3, 4] validando cada elemento."""
        partes = [p for p in str(valor).replace(" ", "").split(",") if p]
        if not partes:
            raise ErrorValidacion(f"Debe indicar al menos un elemento en {campo}.")
        return [cls.entero(p, campo, 1, 10_000_000) for p in partes]
