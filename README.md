# Viajes Aventura – Sistema de gestión de destinos, paquetes y reservas

Aplicación de consola en Python 3.10+ con persistencia en SQLite y autenticación segura con bcrypt.

## Cómo ejecutarla

**Opción 1 (Windows, la más fácil):** doble clic en `iniciar.bat`.
Instala bcrypt si hace falta y abre la aplicación.

**Opción 2 (cualquier sistema):** abrir una terminal en esta carpeta y escribir:

```
pip install bcrypt
python main.py
```

bcrypt es la única dependencia; SQLite ya viene incluido en Python.

En la primera ejecución el sistema pide crear la cuenta de **administrador** y ofrece cargar datos de ejemplo.
Los clientes se registran desde el menú principal.

## Pruebas

```
python -m unittest -v
```

## Estructura

| Archivo | Responsabilidad |
|---|---|
| `main.py` | Punto de entrada, configuración inicial y log |
| `iniciar.bat` | Instala bcrypt si falta y abre la aplicación (Windows) |
| `menu.py` | Interfaz de consola (menús de administrador y cliente) |
| `servicios.py` | Reglas de negocio: destinos, paquetes, reservas |
| `seguridad.py` | bcrypt, autenticación, bloqueo por intentos, control por rol |
| `modelos.py` | Clases del dominio (Usuario, Destino, PaqueteTuristico, Reserva) |
| `repositorios.py` | CRUD con SQL parametrizado |
| `database.py` | Conexión, transacciones y esquema SQLite |
| `validaciones.py` | Validación de entradas |
| `errores.py` | Excepciones propias |
| `test_sistema.py` | Pruebas unitarias |
| `requirements.txt` | Dependencia (bcrypt), por si se prefiere `pip install -r requirements.txt` |

La base de datos y el registro de eventos se crean en `datos/` (no deben subirse a un repositorio).
