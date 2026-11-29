# Viajes Aventura – Sistema de gestión de destinos, paquetes y reservas

Aplicación en Python 3.10+ con persistencia en SQLite, autenticación segura con bcrypt
y una API REST hecha con Flask. La consola y la API usan las mismas clases de servicio,
así que comparten reglas de negocio, seguridad y base de datos.

## Cómo ejecutarla

**Opción 1 (Windows, la más fácil):** doble clic en `iniciar.bat` (consola) o en
`iniciar_api.bat` (API REST). Instalan las dependencias si hace falta.

**Opción 2 (cualquier sistema):** abrir una terminal en esta carpeta y escribir:

```
pip install -r requirements.txt
python main.py
```

Las dependencias son bcrypt y flask; SQLite ya viene incluido en Python.

En la primera ejecución de `main.py` el sistema pide crear la cuenta de **administrador**
y ofrece cargar datos de ejemplo. Los clientes se registran desde el menú o desde la API.

## API REST

```
python api.py
```

Queda disponible en `http://127.0.0.1:5000/api` (solo en el propio equipo). Primero se
inicia sesión con `POST /api/sesion`; la respuesta trae un `token` que se envía en las
rutas protegidas con la cabecera `Authorization: Bearer <token>`. El token vence a los 30 minutos.

| Método | Endpoint | Acceso | Descripción |
|---|---|---|---|
| POST | `/api/usuarios` | público | Registrar cliente |
| POST | `/api/sesion` | público | Iniciar sesión (entrega el token) |
| DELETE | `/api/sesion` | sesión | Cerrar sesión |
| PUT | `/api/sesion/password` | sesión | Cambiar contraseña |
| GET | `/api/destinos` · `/api/destinos/{id}` | público | Listar o ver destinos |
| POST | `/api/destinos` | admin | Registrar destino |
| PUT | `/api/destinos/{id}` | admin | Modificar destino |
| DELETE | `/api/destinos/{id}` | admin | Eliminar destino |
| GET | `/api/paquetes?disponibles=true` · `/api/paquetes/{id}` | público | Listar o ver paquetes con cupos |
| GET | `/api/paquetes/{id}/cotizacion?personas=2` | público | Calcular el monto sin reservar |
| POST | `/api/paquetes` | admin | Crear paquete |
| PUT | `/api/paquetes/{id}` | admin | Modificar paquete |
| DELETE | `/api/paquetes/{id}` | admin | Eliminar paquete sin reservas |
| GET | `/api/reservas` | sesión | Historial (el admin ve todas) |
| POST | `/api/reservas` | cliente | Reservar |
| PUT | `/api/reservas/{id}/cancelar` | sesión | Cancelar reserva propia |

Códigos de respuesta: 200/201/204 éxito · 400 datos inválidos · 401 sin sesión o credenciales
incorrectas · 403 rol sin permiso · 404 no existe · 409 regla de negocio (sin cupos, duplicado).

Ejemplo en PowerShell:

```powershell
$s = Invoke-RestMethod -Method Post http://127.0.0.1:5000/api/sesion -ContentType 'application/json' -Body '{"correo":"ana@correo.cl","password":"Clave#Segura1"}'
$h = @{ Authorization = "Bearer $($s.token)" }
Invoke-RestMethod http://127.0.0.1:5000/api/paquetes?disponibles=true
Invoke-RestMethod -Method Post http://127.0.0.1:5000/api/reservas -Headers $h -ContentType 'application/json' -Body '{"id_paquete":1,"cantidad_personas":2}'
```

## Pruebas

```
python -m unittest -v
```

## Estructura

| Archivo | Responsabilidad |
|---|---|
| `main.py` | Punto de entrada de la consola, configuración inicial y log |
| `api.py` | API REST con Flask: rutas, tokens de sesión y manejo de errores |
| `iniciar.bat` / `iniciar_api.bat` | Instalan las dependencias si faltan y abren la consola o la API (Windows) |
| `menu.py` | Interfaz de consola (menús de administrador y cliente) |
| `servicios.py` | Reglas de negocio: destinos, paquetes, reservas |
| `seguridad.py` | bcrypt, autenticación, bloqueo por intentos, control por rol |
| `modelos.py` | Clases del dominio (Usuario, Destino, PaqueteTuristico, Reserva) |
| `repositorios.py` | CRUD con SQL parametrizado |
| `database.py` | Conexión, transacciones y esquema SQLite |
| `validaciones.py` | Validación de entradas |
| `errores.py` | Excepciones propias |
| `test_sistema.py` / `test_api.py` | Pruebas unitarias del sistema y de la API |
| `requirements.txt` | Dependencias (bcrypt y flask) |

La base de datos y el registro de eventos se crean en `datos/` (no deben subirse a un repositorio).
