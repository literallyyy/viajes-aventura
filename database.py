"""Conexión y esquema de la base de datos SQLite (persistencia)."""

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

ESQUEMA = """
CREATE TABLE IF NOT EXISTS usuarios (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre            TEXT    NOT NULL,
    correo            TEXT    NOT NULL UNIQUE,
    password_hash     TEXT    NOT NULL,
    rol               TEXT    NOT NULL CHECK (rol IN ('admin', 'cliente')),
    intentos_fallidos INTEGER NOT NULL DEFAULT 0,
    bloqueado_hasta   TEXT,
    creado_en         TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS destinos (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre      TEXT    NOT NULL UNIQUE COLLATE NOCASE,
    pais        TEXT    NOT NULL,
    descripcion TEXT    NOT NULL DEFAULT '',
    costo_base  INTEGER NOT NULL CHECK (costo_base > 0)
);

CREATE TABLE IF NOT EXISTS paquetes (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre          TEXT    NOT NULL UNIQUE COLLATE NOCASE,
    fecha_inicio    TEXT    NOT NULL,
    fecha_fin       TEXT    NOT NULL,
    cupos_totales   INTEGER NOT NULL CHECK (cupos_totales > 0),
    costo_adicional INTEGER NOT NULL DEFAULT 0 CHECK (costo_adicional >= 0),
    CHECK (fecha_fin >= fecha_inicio)
);

-- Relación muchos a muchos: un paquete combina varios destinos.
CREATE TABLE IF NOT EXISTS paquete_destino (
    paquete_id INTEGER NOT NULL REFERENCES paquetes(id) ON DELETE CASCADE,
    destino_id INTEGER NOT NULL REFERENCES destinos(id) ON DELETE RESTRICT,
    PRIMARY KEY (paquete_id, destino_id)
);

CREATE TABLE IF NOT EXISTS reservas (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_id        INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE RESTRICT,
    paquete_id        INTEGER NOT NULL REFERENCES paquetes(id) ON DELETE RESTRICT,
    cantidad_personas INTEGER NOT NULL CHECK (cantidad_personas > 0),
    monto_total       INTEGER NOT NULL CHECK (monto_total > 0),
    fecha_reserva     TEXT    NOT NULL,
    estado            TEXT    NOT NULL CHECK (estado IN ('CONFIRMADA', 'CANCELADA'))
);

CREATE INDEX IF NOT EXISTS idx_reservas_usuario ON reservas(usuario_id);
CREATE INDEX IF NOT EXISTS idx_reservas_paquete ON reservas(paquete_id);
"""


class BaseDatos:
    """Encapsula el acceso a SQLite. Cada operación abre y cierra su conexión."""

    def __init__(self, ruta):
        self.ruta = Path(ruta)

    def _conectar(self):
        # isolation_level=None: las transacciones se controlan explícitamente.
        conexion = sqlite3.connect(self.ruta, timeout=10, isolation_level=None)
        conexion.row_factory = sqlite3.Row
        conexion.execute("PRAGMA foreign_keys = ON")  # SQLite las trae desactivadas
        return conexion

    def inicializar(self):
        """Crea la carpeta, el archivo y las tablas si no existen."""
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        with self.consulta() as conexion:
            conexion.executescript(ESQUEMA)
        if os.name == "posix":
            os.chmod(self.ruta, 0o600)  # solo el dueño puede leer el archivo

    @contextmanager
    def consulta(self):
        """Conexión para lecturas (autocommit)."""
        conexion = self._conectar()
        try:
            yield conexion
        finally:
            conexion.close()

    @contextmanager
    def transaccion(self):
        """Conexión para escrituras: confirma si todo sale bien, revierte si falla.

        BEGIN IMMEDIATE toma el bloqueo de escritura al inicio, lo que evita
        que dos reservas simultáneas superen los cupos de un paquete.
        """
        conexion = self._conectar()
        try:
            conexion.execute("BEGIN IMMEDIATE")
            yield conexion
            conexion.execute("COMMIT")
        except BaseException:
            if conexion.in_transaction:
                conexion.execute("ROLLBACK")
            raise
        finally:
            conexion.close()
