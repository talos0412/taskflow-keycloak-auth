# TaskFlow · Autenticación y Control de Roles con Keycloak y FastAPI

Aplicación web funcional de gestión de tareas desarrollada con **Python (FastAPI)** e integrada con **Keycloak** mediante **OAuth 2.0 (Authorization Code Flow)**, **OpenID Connect (OIDC)** y verificación criptográfica de tokens **JWT (RS256)** para el control de acceso basado en roles (**RBAC**).

## Tecnologías utilizadas

- **Backend:** Python 3.12, FastAPI, Uvicorn, HTTPX, PyJWT (`RS256` con JWKS), ItsDangerous, Jinja2.
- **Servidor de Identidad (IAM):** Keycloak 26.0.7 (`start-dev --import-realm`).
- **Contenedores:** Docker y Docker Compose.

## Funcionalidades implementadas

- **Inicio y cierre de sesión con Keycloak:** redirección al login centralizado de Keycloak (`/login`), intercambio de código por tokens (`/callback`) y cierre de sesión único en la app y en Keycloak (`/logout`).
- **Acceso exclusivo para usuarios autenticados (`/dashboard`):** muestra el perfil del usuario, los roles activos en su JWT (`user`, `admin`) y permite crear o actualizar tareas.
- **Control de acceso basado en roles (`/admin`):** ruta exclusiva para usuarios con rol `admin` (permite eliminar tareas del sistema). Si un usuario con rol `user` intenta ingresar, recibe una página `403 Forbidden`.

## Credenciales de prueba (precargadas en el Realm)

| Usuario | Contraseña | Roles asignados | Acceso |
| --- | --- | --- | --- |
| `admin` | `admin123` | `admin`, `user` | Panel de Usuario (`/dashboard`) y Panel de Administrador (`/admin`) |
| `usuario` | `usuario123` | `user` | Panel de Usuario (`/dashboard`); `403 Forbidden` en `/admin` |

## Instrucciones para configurar y levantar con Docker

1. Clonar el repositorio y entrar a la carpeta del proyecto:
   ```bash
   git clone https://github.com/talos0412/taskflow-keycloak-auth.git
   cd auth-keycloak-app
   ```

2. Construir e iniciar Keycloak y la aplicación web:
   ```bash
   docker compose up -d --build
   ```

3. Esperar unos segundos a que Keycloak termine de importar `keycloak/realm-export.json` y verificar los contenedores:
   ```bash
   docker compose ps
   ```

4. Abrir la aplicación en el navegador:
   - **Aplicación Web (TaskFlow):** http://localhost:8000
   - **Consola de Administración de Keycloak:** http://localhost:8081 (usuario `admin`, contraseña `admin`)

5. Para detener los servicios:
   ```bash
   docker compose down
   ```

## Capturas de pantalla

![Inicio de sesión en Keycloak](docs/screenshots/01-login-keycloak.png)
*Pantalla de inicio de sesión centralizada de Keycloak al pulsar "Iniciar sesión".*

![Panel de usuario autenticado](docs/screenshots/02-dashboard-user.png)
*Panel `/dashboard` mostrando sesión activa, roles del JWT y gestión de tareas.*

![Panel exclusivo de administrador](docs/screenshots/03-admin-panel.png)
*Panel `/admin` accesible únicamente para el rol `admin`.*

![Acceso denegado 403 para rol insuficiente](docs/screenshots/04-access-denied-403.png)
*Respuesta `403 Forbidden` cuando un usuario con rol `user` intenta acceder a `/admin`.*


