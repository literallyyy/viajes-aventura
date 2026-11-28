"""Interfaz de consola de Viajes Aventura (capa de presentación)."""

import getpass
import logging
import sqlite3

from errores import ErrorAutenticacion, ErrorNegocio, ErrorPermiso, ErrorValidacion
from validaciones import Validador

registro = logging.getLogger("viajes_aventura.menu")
ERRORES_ESPERADOS = (ErrorValidacion, ErrorNegocio, ErrorAutenticacion, ErrorPermiso)


def pesos(monto):
    return "$" + f"{monto:,}".replace(",", ".")


def leer(mensaje):
    return input(mensaje).strip()


def leer_password(mensaje="Contraseña: "):
    # getpass no muestra lo que se escribe en pantalla.
    return getpass.getpass(mensaje)


def titulo(texto):
    print("\n" + "=" * 60)
    print(texto.center(60))
    print("=" * 60)


class AplicacionConsola:
    def __init__(self, autenticacion, destinos, paquetes, reservas):
        self.auth = autenticacion
        self.destinos = destinos
        self.paquetes = paquetes
        self.reservas = reservas
        self.usuario = None  # sesión activa

    # ------------------------------------------------------------------ utilidades
    def ejecutar_accion(self, accion):
        """Ejecuta una opción del menú mostrando errores sin detalles internos."""
        try:
            accion()
        except ERRORES_ESPERADOS as error:
            print(f"\n[!] {error}")
        except sqlite3.Error:
            registro.exception("Error de base de datos")
            print("\n[!] No fue posible completar la operación con la base de datos.")
        except Exception:
            registro.exception("Error inesperado")
            print("\n[!] Ocurrió un error inesperado. Se registró en el archivo de eventos.")

    def menu(self, nombre, opciones):
        """opciones: lista de (texto, función). Devuelve cuando el usuario elige 0."""
        while True:
            titulo(nombre)
            for numero, (texto, _) in enumerate(opciones, start=1):
                print(f"  {numero}. {texto}")
            print("  0. Volver / Salir")
            eleccion = leer("\nSeleccione una opción: ")
            if eleccion == "0":
                return
            if eleccion.isdigit() and 1 <= int(eleccion) <= len(opciones):
                self.ejecutar_accion(opciones[int(eleccion) - 1][1])
            else:
                print("[!] Opción no válida.")

    # ------------------------------------------------------------------ inicio
    def iniciar(self):
        self.menu("VIAJES AVENTURA", [
            ("Iniciar sesión", self.iniciar_sesion),
            ("Registrarse como cliente", self.registrarse),
            ("Ver paquetes disponibles", self.listar_paquetes_disponibles),
        ])
        print("\nGracias por usar Viajes Aventura.")

    def registrarse(self):
        titulo("REGISTRO DE CLIENTE")
        print("La contraseña debe tener 8+ caracteres, mayúscula, minúscula, número y símbolo.")
        nombre = leer("Nombre completo: ")
        correo = leer("Correo: ")
        password = leer_password("Contraseña: ")
        confirmacion = leer_password("Repita la contraseña: ")
        self.auth.registrar_usuario(nombre, correo, password, confirmacion)
        print("\n[OK] Usuario registrado correctamente. Ya puede iniciar sesión.")

    def iniciar_sesion(self):
        titulo("INICIO DE SESIÓN")
        correo = leer("Correo: ")
        password = leer_password()
        self.usuario = self.auth.iniciar_sesion(correo, password)
        print(f"\n[OK] Bienvenido/a, {self.usuario.nombre}.")
        try:
            if self.usuario.es_administrador():
                self.menu_administrador()
            else:
                self.menu_cliente()
        finally:
            self.usuario = None
            print("\nSesión cerrada.")

    def cambiar_password(self):
        titulo("CAMBIAR CONTRASEÑA")
        actual = leer_password("Contraseña actual: ")
        nueva = leer_password("Nueva contraseña: ")
        confirmacion = leer_password("Repita la nueva contraseña: ")
        self.auth.cambiar_password(self.usuario, actual, nueva, confirmacion)
        print("\n[OK] Contraseña actualizada correctamente.")

    # ------------------------------------------------------------------ administrador
    def menu_administrador(self):
        self.menu(f"ADMINISTRADOR · {self.usuario.nombre}", [
            ("Gestionar destinos", self.menu_destinos),
            ("Gestionar paquetes turísticos", self.menu_paquetes),
            ("Ver todas las reservas", self.ver_historial),
            ("Cambiar contraseña", self.cambiar_password),
        ])

    def menu_destinos(self):
        self.menu("GESTIÓN DE DESTINOS", [
            ("Listar destinos", self.listar_destinos),
            ("Registrar destino", self.registrar_destino),
            ("Modificar destino", self.modificar_destino),
            ("Eliminar destino", self.eliminar_destino),
        ])

    def listar_destinos(self):
        destinos = self.destinos.listar()
        if not destinos:
            print("\nNo hay destinos registrados.")
            return
        print(f"\n{'ID':>4}  {'Destino':<22}{'País':<16}{'Costo base':>14}")
        for d in destinos:
            print(f"{d.id:>4}  {d.nombre[:21]:<22}{d.pais[:15]:<16}{pesos(d.costo_base):>14}")

    def registrar_destino(self):
        titulo("NUEVO DESTINO")
        destino = self.destinos.registrar(
            self.usuario, leer("Nombre: "), leer("País: "),
            leer("Descripción (opcional): "), leer("Costo base por persona (CLP): "),
        )
        print(f"\n[OK] Destino '{destino.nombre}' registrado con ID {destino.id}.")

    def modificar_destino(self):
        self.listar_destinos()
        destino = self.destinos.obtener(leer("\nID del destino a modificar: "))
        print("Deje en blanco los campos que no desea cambiar.")
        destino = self.destinos.modificar(
            self.usuario, destino.id,
            leer(f"Nombre [{destino.nombre}]: "), leer(f"País [{destino.pais}]: "),
            leer("Descripción: "), leer(f"Costo base [{destino.costo_base}]: "),
        )
        print(f"\n[OK] Destino '{destino.nombre}' actualizado.")

    def eliminar_destino(self):
        self.listar_destinos()
        destino = self.destinos.obtener(leer("\nID del destino a eliminar: "))
        if leer(f"¿Confirma eliminar '{destino.nombre}'? (s/n): ").lower() == "s":
            self.destinos.eliminar(self.usuario, destino.id)
            print("\n[OK] Destino eliminado.")
        else:
            print("Operación cancelada.")

    def menu_paquetes(self):
        self.menu("GESTIÓN DE PAQUETES", [
            ("Listar paquetes", self.listar_paquetes),
            ("Calcular costo de una combinación de destinos", self.cotizar_combinacion),
            ("Crear paquete", self.crear_paquete),
            ("Modificar paquete", self.modificar_paquete),
            ("Eliminar paquete", self.eliminar_paquete),
        ])

    def _imprimir_paquetes(self, filas):
        if not filas:
            print("\nNo hay paquetes para mostrar.")
            return
        print(f"\n{'ID':>4}  {'Paquete':<26}{'Inicio':<12}{'Días':>5}{'Cupos':>7}{'Precio/pers.':>15}")
        for p, disponibles in filas:
            print(f"{p.id:>4}  {p.nombre[:25]:<26}{p.fecha_inicio.isoformat():<12}"
                  f"{p.duracion_dias():>5}{disponibles:>7}{pesos(p.calcular_costo()):>15}")
            print(f"{'':6}Destinos: {', '.join(str(d) for d in p.destinos)}")

    def listar_paquetes(self):
        self._imprimir_paquetes(self.paquetes.listar())

    def listar_paquetes_disponibles(self):
        titulo("PAQUETES DISPONIBLES")
        self._imprimir_paquetes(self.paquetes.listar(solo_disponibles=True))

    def cotizar_combinacion(self):
        self.listar_destinos()
        ids = Validador.lista_ids(leer("\nIDs de destinos separados por coma: "))
        total, destinos = self.paquetes.cotizar(ids, leer("Costo adicional (CLP, Enter = 0): "))
        for d in destinos:
            print(f"  - {d}: {pesos(d.costo_base)}")
        print(f"Costo total por persona: {pesos(total)}")

    def crear_paquete(self):
        titulo("NUEVO PAQUETE")
        self.listar_destinos()
        # 1) El administrador define destinos, fechas, cupos y costos; el sistema valida y calcula.
        paquete = self.paquetes.previsualizar(
            self.usuario,
            leer("\nNombre del paquete: "),
            leer("Fecha de inicio (AAAA-MM-DD): "),
            leer("Fecha de término (AAAA-MM-DD): "),
            leer("Cupos totales: "),
            leer("Costo adicional por persona (traslados, seguro; Enter = 0): ") or 0,
            Validador.lista_ids(leer("IDs de destinos separados por coma: ")),
        )
        # 2) El administrador revisa el costo calculado y confirma.
        print(f"\nResumen: {paquete.nombre} | {paquete.fecha_inicio} al {paquete.fecha_fin} "
              f"({paquete.duracion_dias()} días) | {paquete.cupos_totales} cupos")
        for d in paquete.destinos:
            print(f"  - {d}: {pesos(d.costo_base)}")
        if paquete.costo_adicional:
            print(f"  - Costos adicionales: {pesos(paquete.costo_adicional)}")
        print(f"Costo calculado por persona: {pesos(paquete.calcular_costo())}")
        if leer("¿Confirma el paquete? (s/n): ").lower() != "s":
            print("Paquete descartado.")
            return
        # 3) El sistema guarda y publica el paquete en el catálogo.
        self.paquetes.guardar(self.usuario, paquete)
        print(f"\n[OK] Paquete '{paquete.nombre}' publicado con ID {paquete.id}.")

    def modificar_paquete(self):
        self.listar_paquetes()
        paquete = self.paquetes.obtener(leer("\nID del paquete a modificar: "))
        print("Deje en blanco los campos que no desea cambiar.")
        nombre = leer(f"Nombre [{paquete.nombre}]: ")
        inicio = leer(f"Fecha de inicio [{paquete.fecha_inicio}]: ")
        fin = leer(f"Fecha de término [{paquete.fecha_fin}]: ")
        cupos = leer(f"Cupos totales [{paquete.cupos_totales}]: ")
        adicional = leer(f"Costo adicional [{paquete.costo_adicional}]: ")
        ids_texto = leer(f"IDs de destinos [{','.join(str(d.id) for d in paquete.destinos)}]: ")
        ids = Validador.lista_ids(ids_texto) if ids_texto else None
        paquete = self.paquetes.modificar(self.usuario, paquete.id, nombre, inicio, fin,
                                          cupos, adicional, ids)
        print(f"\n[OK] Paquete actualizado. Precio por persona: {pesos(paquete.calcular_costo())}.")

    def eliminar_paquete(self):
        self.listar_paquetes()
        paquete = self.paquetes.obtener(leer("\nID del paquete a eliminar: "))
        if leer(f"¿Confirma eliminar '{paquete.nombre}'? (s/n): ").lower() == "s":
            self.paquetes.eliminar(self.usuario, paquete.id)
            print("\n[OK] Paquete eliminado.")
        else:
            print("Operación cancelada.")

    # ------------------------------------------------------------------ cliente
    def menu_cliente(self):
        self.menu(f"CLIENTE · {self.usuario.nombre}", [
            ("Ver paquetes disponibles", self.listar_paquetes_disponibles),
            ("Consultar disponibilidad de un paquete", self.consultar_disponibilidad),
            ("Realizar reserva", self.realizar_reserva),
            ("Ver mi historial de reservas", self.ver_historial),
            ("Cancelar una reserva", self.cancelar_reserva),
            ("Cambiar contraseña", self.cambiar_password),
        ])

    def consultar_disponibilidad(self):
        paquete = self.paquetes.obtener(leer("ID del paquete: "))
        disponibles = self.paquetes.cupos_disponibles(paquete)
        print(f"\n{paquete.nombre}: {paquete.fecha_inicio} al {paquete.fecha_fin} "
              f"({paquete.duracion_dias()} días)")
        for d in paquete.destinos:
            print(f"  - {d}: {pesos(d.costo_base)}")
        if paquete.costo_adicional:
            print(f"  - Costos adicionales: {pesos(paquete.costo_adicional)}")
        print(f"Precio por persona: {pesos(paquete.calcular_costo())}")
        print(f"Cupos disponibles: {disponibles}")

    def realizar_reserva(self):
        titulo("NUEVA RESERVA")
        self.listar_paquetes_disponibles()
        id_paquete = leer("\nID del paquete a reservar: ")
        personas = leer("Cantidad de personas: ")
        paquete, monto, disponibles = self.reservas.cotizar(id_paquete, personas)
        print(f"\nPaquete: {paquete.nombre} | Cupos disponibles: {disponibles}")
        print(f"Total a pagar: {pesos(monto)}")
        if leer("¿Confirma la reserva? (s/n): ").lower() != "s":
            print("Reserva no confirmada.")
            return
        reserva = self.reservas.reservar(self.usuario, paquete.id, personas)
        print(f"\n[OK] Reserva N° {reserva.id} confirmada por {pesos(reserva.monto_total)}.")

    def ver_historial(self):
        reservas = self.reservas.historial(self.usuario)
        if not reservas:
            print("\nNo hay reservas registradas.")
            return
        admin = self.usuario.es_administrador()
        print(f"\n{'N°':>4}  {'Fecha reserva':<17}{'Paquete':<24}{'Pers.':>6}{'Total':>14}  Estado"
              + ("     Cliente" if admin else ""))
        for r in reservas:
            linea = (f"{r.id:>4}  {r.fecha_reserva.strftime('%Y-%m-%d %H:%M'):<17}"
                     f"{r.nombre_paquete[:23]:<24}{r.cantidad_personas:>6}"
                     f"{pesos(r.monto_total):>14}  {r.estado:<10}")
            print(linea + (f" {r.correo_cliente}" if admin else ""))

    def cancelar_reserva(self):
        self.ver_historial()
        id_reserva = leer("\nN° de reserva a cancelar: ")
        if leer("¿Confirma la cancelación? (s/n): ").lower() == "s":
            reserva = self.reservas.cancelar(self.usuario, id_reserva)
            print(f"\n[OK] Reserva N° {reserva.id} cancelada. Los cupos quedaron liberados.")
