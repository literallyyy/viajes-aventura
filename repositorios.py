"""Repositorios: traducen objetos del dominio a filas SQL y viceversa (CRUD).

Todas las consultas usan parámetros (?) y nunca concatenan texto del
usuario, lo que previene la inyección SQL.
"""

import sqlite3
from datetime import date, datetime

from errores import ErrorNegocio, ErrorNoEncontrado, ErrorValidacion
from modelos import Destino, PaqueteTuristico, Reserva, Usuario


class UsuarioRepositorio:
    def __init__(self, bd):
        self._bd = bd

    @staticmethod
    def _a_objeto(fila):
        bloqueo = fila["bloqueado_hasta"]
        return Usuario(
            fila["nombre"], fila["correo"], fila["password_hash"], fila["rol"],
            id_usuario=fila["id"],
            intentos_fallidos=fila["intentos_fallidos"],
            bloqueado_hasta=datetime.fromisoformat(bloqueo) if bloqueo else None,
        )

    def crear(self, usuario):
        try:
            with self._bd.transaccion() as con:
                cursor = con.execute(
                    "INSERT INTO usuarios (nombre, correo, password_hash, rol) VALUES (?, ?, ?, ?)",
                    (usuario.nombre, usuario.correo, usuario.password_hash, usuario.rol),
                )
                return cursor.lastrowid
        except sqlite3.IntegrityError:
            raise ErrorValidacion("El correo ya se encuentra registrado.") from None

    def buscar_por_correo(self, correo):
        with self._bd.consulta() as con:
            fila = con.execute(
                "SELECT * FROM usuarios WHERE correo = ?", (correo.lower(),)
            ).fetchone()
        return self._a_objeto(fila) if fila else None

    def actualizar_estado_acceso(self, usuario):
        bloqueo = usuario.bloqueado_hasta.isoformat() if usuario.bloqueado_hasta else None
        with self._bd.transaccion() as con:
            con.execute(
                "UPDATE usuarios SET intentos_fallidos = ?, bloqueado_hasta = ? WHERE id = ?",
                (usuario.intentos_fallidos, bloqueo, usuario.id),
            )

    def actualizar_password(self, id_usuario, nuevo_hash):
        with self._bd.transaccion() as con:
            con.execute(
                "UPDATE usuarios SET password_hash = ? WHERE id = ?", (nuevo_hash, id_usuario)
            )

    def existe_administrador(self):
        with self._bd.consulta() as con:
            return con.execute(
                "SELECT 1 FROM usuarios WHERE rol = 'admin' LIMIT 1"
            ).fetchone() is not None


class DestinoRepositorio:
    def __init__(self, bd):
        self._bd = bd

    @staticmethod
    def _a_objeto(fila):
        return Destino(fila["nombre"], fila["pais"], fila["descripcion"],
                       fila["costo_base"], id_destino=fila["id"])

    def crear(self, destino):
        try:
            with self._bd.transaccion() as con:
                cursor = con.execute(
                    "INSERT INTO destinos (nombre, pais, descripcion, costo_base) VALUES (?, ?, ?, ?)",
                    (destino.nombre, destino.pais, destino.descripcion, destino.costo_base),
                )
                return cursor.lastrowid
        except sqlite3.IntegrityError:
            raise ErrorNegocio("Ya existe un destino con ese nombre.") from None

    def listar(self):
        with self._bd.consulta() as con:
            filas = con.execute("SELECT * FROM destinos ORDER BY nombre").fetchall()
        return [self._a_objeto(f) for f in filas]

    def buscar_por_id(self, id_destino):
        with self._bd.consulta() as con:
            fila = con.execute("SELECT * FROM destinos WHERE id = ?", (id_destino,)).fetchone()
        return self._a_objeto(fila) if fila else None

    def actualizar(self, destino):
        try:
            with self._bd.transaccion() as con:
                con.execute(
                    "UPDATE destinos SET nombre = ?, pais = ?, descripcion = ?, costo_base = ? WHERE id = ?",
                    (destino.nombre, destino.pais, destino.descripcion, destino.costo_base, destino.id),
                )
        except sqlite3.IntegrityError:
            raise ErrorNegocio("Ya existe otro destino con ese nombre.") from None

    def eliminar(self, id_destino):
        try:
            with self._bd.transaccion() as con:
                cursor = con.execute("DELETE FROM destinos WHERE id = ?", (id_destino,))
                if cursor.rowcount == 0:
                    raise ErrorNoEncontrado("El destino indicado no existe.")
        except sqlite3.IntegrityError:
            raise ErrorNegocio(
                "No se puede eliminar: el destino forma parte de uno o más paquetes."
            ) from None


class PaqueteRepositorio:
    def __init__(self, bd):
        self._bd = bd

    @staticmethod
    def _destinos_de(con, id_paquete):
        filas = con.execute(
            """SELECT d.* FROM destinos d
               JOIN paquete_destino pd ON pd.destino_id = d.id
               WHERE pd.paquete_id = ? ORDER BY d.nombre""",
            (id_paquete,),
        ).fetchall()
        return [DestinoRepositorio._a_objeto(f) for f in filas]

    def _a_objeto(self, con, fila):
        return PaqueteTuristico(
            fila["nombre"], fila["fecha_inicio"], fila["fecha_fin"], fila["cupos_totales"],
            costo_adicional=fila["costo_adicional"],
            destinos=self._destinos_de(con, fila["id"]),
            id_paquete=fila["id"],
        )

    @staticmethod
    def _guardar_destinos(con, paquete):
        con.execute("DELETE FROM paquete_destino WHERE paquete_id = ?", (paquete.id,))
        con.executemany(
            "INSERT INTO paquete_destino (paquete_id, destino_id) VALUES (?, ?)",
            [(paquete.id, d.id) for d in paquete.destinos],
        )

    def crear(self, paquete):
        try:
            with self._bd.transaccion() as con:
                cursor = con.execute(
                    """INSERT INTO paquetes (nombre, fecha_inicio, fecha_fin, cupos_totales, costo_adicional)
                       VALUES (?, ?, ?, ?, ?)""",
                    (paquete.nombre, paquete.fecha_inicio.isoformat(), paquete.fecha_fin.isoformat(),
                     paquete.cupos_totales, paquete.costo_adicional),
                )
                paquete.id = cursor.lastrowid
                self._guardar_destinos(con, paquete)
                return paquete.id
        except sqlite3.IntegrityError:
            paquete.id = None
            raise ErrorNegocio("Ya existe un paquete con ese nombre.") from None

    def listar(self):
        with self._bd.consulta() as con:
            filas = con.execute("SELECT * FROM paquetes ORDER BY fecha_inicio, nombre").fetchall()
            return [self._a_objeto(con, f) for f in filas]

    def buscar_por_id(self, id_paquete):
        with self._bd.consulta() as con:
            fila = con.execute("SELECT * FROM paquetes WHERE id = ?", (id_paquete,)).fetchone()
            return self._a_objeto(con, fila) if fila else None

    def actualizar(self, paquete):
        try:
            with self._bd.transaccion() as con:
                con.execute(
                    """UPDATE paquetes SET nombre = ?, fecha_inicio = ?, fecha_fin = ?,
                       cupos_totales = ?, costo_adicional = ? WHERE id = ?""",
                    (paquete.nombre, paquete.fecha_inicio.isoformat(), paquete.fecha_fin.isoformat(),
                     paquete.cupos_totales, paquete.costo_adicional, paquete.id),
                )
                self._guardar_destinos(con, paquete)
        except sqlite3.IntegrityError:
            raise ErrorNegocio("Ya existe otro paquete con ese nombre.") from None

    def eliminar(self, id_paquete):
        try:
            with self._bd.transaccion() as con:
                cursor = con.execute("DELETE FROM paquetes WHERE id = ?", (id_paquete,))
                if cursor.rowcount == 0:
                    raise ErrorNoEncontrado("El paquete indicado no existe.")
        except sqlite3.IntegrityError:
            raise ErrorNegocio(
                "No se puede eliminar: el paquete tiene reservas asociadas."
            ) from None

    def cupos_ocupados(self, id_paquete):
        with self._bd.consulta() as con:
            return _cupos_ocupados(con, id_paquete)


def _cupos_ocupados(con, id_paquete):
    return con.execute(
        """SELECT COALESCE(SUM(cantidad_personas), 0) FROM reservas
           WHERE paquete_id = ? AND estado = 'CONFIRMADA'""",
        (id_paquete,),
    ).fetchone()[0]


class ReservaRepositorio:
    _SELECT = """
        SELECT r.*, p.nombre AS nombre_paquete, p.fecha_inicio, u.correo
        FROM reservas r
        JOIN paquetes p ON p.id = r.paquete_id
        JOIN usuarios u ON u.id = r.usuario_id
    """

    def __init__(self, bd):
        self._bd = bd

    @staticmethod
    def _a_objeto(fila):
        return Reserva(
            fila["usuario_id"], fila["paquete_id"], fila["cantidad_personas"], fila["monto_total"],
            fecha_reserva=datetime.fromisoformat(fila["fecha_reserva"]),
            estado=fila["estado"], id_reserva=fila["id"],
            nombre_paquete=fila["nombre_paquete"],
            fecha_viaje=date.fromisoformat(fila["fecha_inicio"]),
            correo_cliente=fila["correo"],
        )

    def crear_con_control_de_cupos(self, reserva):
        """Verifica cupos e inserta en la MISMA transacción (sin sobreventa)."""
        with self._bd.transaccion() as con:
            fila = con.execute(
                "SELECT cupos_totales FROM paquetes WHERE id = ?", (reserva.id_paquete,)
            ).fetchone()
            if fila is None:
                raise ErrorNoEncontrado("El paquete indicado no existe.")
            disponibles = fila["cupos_totales"] - _cupos_ocupados(con, reserva.id_paquete)
            if reserva.cantidad_personas > disponibles:
                raise ErrorNegocio(f"Cupos insuficientes. Disponibles: {max(disponibles, 0)}.")
            cursor = con.execute(
                """INSERT INTO reservas (usuario_id, paquete_id, cantidad_personas,
                                         monto_total, fecha_reserva, estado)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (reserva.id_usuario, reserva.id_paquete, reserva.cantidad_personas,
                 reserva.monto_total, reserva.fecha_reserva.isoformat(), reserva.estado),
            )
            return cursor.lastrowid

    def listar_por_usuario(self, id_usuario):
        with self._bd.consulta() as con:
            filas = con.execute(
                self._SELECT + " WHERE r.usuario_id = ? ORDER BY r.fecha_reserva DESC",
                (id_usuario,),
            ).fetchall()
        return [self._a_objeto(f) for f in filas]

    def listar_todas(self):
        with self._bd.consulta() as con:
            filas = con.execute(self._SELECT + " ORDER BY r.fecha_reserva DESC").fetchall()
        return [self._a_objeto(f) for f in filas]

    def buscar_por_id(self, id_reserva):
        with self._bd.consulta() as con:
            fila = con.execute(self._SELECT + " WHERE r.id = ?", (id_reserva,)).fetchone()
        return self._a_objeto(fila) if fila else None

    def actualizar_estado(self, reserva):
        with self._bd.transaccion() as con:
            con.execute("UPDATE reservas SET estado = ? WHERE id = ?", (reserva.estado, reserva.id))
