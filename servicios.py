"""Lógica de negocio: gestión de destinos, paquetes y reservas."""

from datetime import date

from errores import ErrorNegocio, ErrorNoEncontrado, ErrorPermiso, ErrorValidacion
from modelos import Destino, PaqueteTuristico, Reserva
from seguridad import requerir_administrador, requerir_sesion
from validaciones import Validador


class GestionDestinos:
    def __init__(self, repo_destinos):
        self._repo = repo_destinos

    def listar(self):
        return self._repo.listar()

    def obtener(self, id_destino):
        destino = self._repo.buscar_por_id(Validador.entero(id_destino, "ID de destino", 1, 10_000_000))
        if destino is None:
            raise ErrorNoEncontrado("El destino indicado no existe.")
        return destino

    def registrar(self, usuario, nombre, pais, descripcion, costo_base):
        requerir_administrador(usuario)
        destino = Destino(nombre, pais, descripcion, costo_base)
        destino.id = self._repo.crear(destino)
        return destino

    def modificar(self, usuario, id_destino, nombre="", pais="", descripcion="", costo_base=""):
        """Los campos vacíos conservan su valor actual."""
        requerir_administrador(usuario)
        destino = self.obtener(id_destino)
        if str(nombre).strip():
            destino.nombre = nombre
        if str(pais).strip():
            destino.pais = pais
        if str(descripcion).strip():
            destino.descripcion = descripcion
        if str(costo_base).strip():
            destino.costo_base = costo_base
        self._repo.actualizar(destino)
        return destino

    def eliminar(self, usuario, id_destino):
        requerir_administrador(usuario)
        self._repo.eliminar(self.obtener(id_destino).id)


class GestionPaquetes:
    def __init__(self, repo_paquetes, gestion_destinos):
        self._repo = repo_paquetes
        self._destinos = gestion_destinos

    def listar(self, solo_disponibles=False):
        """Devuelve pares (paquete, cupos_disponibles)."""
        resultado = []
        for paquete in self._repo.listar():
            disponibles = self.cupos_disponibles(paquete)
            if not solo_disponibles or disponibles > 0:
                resultado.append((paquete, disponibles))
        return resultado

    def obtener(self, id_paquete):
        paquete = self._repo.buscar_por_id(Validador.entero(id_paquete, "ID de paquete", 1, 10_000_000))
        if paquete is None:
            raise ErrorNoEncontrado("El paquete indicado no existe.")
        return paquete

    def cupos_disponibles(self, paquete):
        """Consulta de disponibilidad: 0 si el paquete ya comenzó o no quedan cupos."""
        if not paquete.esta_vigente():
            return 0
        return max(paquete.cupos_totales - self._repo.cupos_ocupados(paquete.id), 0)

    def cotizar(self, ids_destinos, costo_adicional=0):
        """Calcula el costo por persona de una combinación de destinos antes de crearla."""
        destinos = [self._destinos.obtener(i) for i in ids_destinos]
        costo_adicional = Validador.monto(costo_adicional or 0, "Costo adicional", minimo=0)
        return sum(d.costo_base for d in destinos) + costo_adicional, destinos

    def previsualizar(self, usuario, nombre, fecha_inicio, fecha_fin, cupos, costo_adicional, ids_destinos):
        """Valida los datos y calcula el costo SIN guardar (pasos «Validar» y «Calcular costo» del BPMN)."""
        requerir_administrador(usuario)
        destinos = [self._destinos.obtener(i) for i in ids_destinos]
        paquete = PaqueteTuristico(nombre, fecha_inicio, fecha_fin, cupos, costo_adicional, destinos)
        if not paquete.esta_vigente():
            raise ErrorValidacion("La fecha de inicio debe ser posterior a la fecha actual.")
        paquete.validar_para_guardar()
        return paquete

    def guardar(self, usuario, paquete):
        """Guarda y publica un paquete ya validado y confirmado por el administrador."""
        requerir_administrador(usuario)
        paquete.validar_para_guardar()
        self._repo.crear(paquete)
        return paquete

    def crear(self, usuario, nombre, fecha_inicio, fecha_fin, cupos, costo_adicional, ids_destinos):
        paquete = self.previsualizar(usuario, nombre, fecha_inicio, fecha_fin, cupos,
                                     costo_adicional, ids_destinos)
        return self.guardar(usuario, paquete)

    def modificar(self, usuario, id_paquete, nombre="", fecha_inicio="", fecha_fin="",
                  cupos="", costo_adicional="", ids_destinos=None):
        """Los campos vacíos (o ids_destinos=None) conservan su valor actual."""
        requerir_administrador(usuario)
        actual = self.obtener(id_paquete)
        destinos = (actual.destinos if ids_destinos is None
                    else [self._destinos.obtener(i) for i in ids_destinos])
        nuevo = PaqueteTuristico(
            nombre if str(nombre).strip() else actual.nombre,
            fecha_inicio if str(fecha_inicio).strip() else actual.fecha_inicio,
            fecha_fin if str(fecha_fin).strip() else actual.fecha_fin,
            cupos if str(cupos).strip() else actual.cupos_totales,
            costo_adicional if str(costo_adicional).strip() else actual.costo_adicional,
            destinos,
            id_paquete=actual.id,
        )
        nuevo.validar_para_guardar()
        ocupados = self._repo.cupos_ocupados(actual.id)
        if nuevo.cupos_totales < ocupados:
            raise ErrorNegocio(f"No se puede reducir los cupos por debajo de los ya reservados ({ocupados}).")
        self._repo.actualizar(nuevo)
        return nuevo

    def eliminar(self, usuario, id_paquete):
        requerir_administrador(usuario)
        self._repo.eliminar(self.obtener(id_paquete).id)


class GestionReservas:
    MAX_PERSONAS = 20

    def __init__(self, repo_reservas, gestion_paquetes):
        self._repo = repo_reservas
        self._paquetes = gestion_paquetes

    def cotizar(self, id_paquete, cantidad_personas):
        """Devuelve (paquete, monto_total, cupos_disponibles) sin guardar nada."""
        paquete = self._paquetes.obtener(id_paquete)
        personas = Validador.entero(cantidad_personas, "Cantidad de personas", 1, self.MAX_PERSONAS)
        disponibles = self._paquetes.cupos_disponibles(paquete)
        return paquete, Reserva.calcular_monto(paquete, personas), disponibles

    def reservar(self, usuario, id_paquete, cantidad_personas):
        requerir_sesion(usuario)
        if usuario.es_administrador():
            raise ErrorPermiso("Las reservas se realizan con una cuenta de cliente.")
        paquete, monto, disponibles = self.cotizar(id_paquete, cantidad_personas)
        if not paquete.esta_vigente():
            raise ErrorNegocio("El paquete ya inició y no admite nuevas reservas.")
        reserva = Reserva(usuario.id, paquete.id, cantidad_personas, monto,
                          nombre_paquete=paquete.nombre, fecha_viaje=paquete.fecha_inicio,
                          correo_cliente=usuario.correo)
        # El repositorio vuelve a contar los cupos dentro de la transacción.
        reserva.id = self._repo.crear_con_control_de_cupos(reserva)
        return reserva

    def historial(self, usuario):
        """El cliente ve solo sus reservas; el administrador ve todas."""
        requerir_sesion(usuario)
        if usuario.es_administrador():
            return self._repo.listar_todas()
        return self._repo.listar_por_usuario(usuario.id)

    def cancelar(self, usuario, id_reserva):
        requerir_sesion(usuario)
        reserva = self._repo.buscar_por_id(Validador.entero(id_reserva, "ID de reserva", 1, 10_000_000))
        # Un cliente no puede ver ni cancelar reservas ajenas; se responde igual
        # que si no existiera para no revelar información.
        if reserva is None or (not usuario.es_administrador() and reserva.id_usuario != usuario.id):
            raise ErrorNoEncontrado("La reserva indicada no existe.")
        if reserva.fecha_viaje <= date.today():
            raise ErrorNegocio("No se puede cancelar una reserva de un viaje que ya inició.")
        reserva.cancelar()
        self._repo.actualizar_estado(reserva)
        return reserva
