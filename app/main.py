import os
import secrets
from datetime import datetime
from urllib.parse import urlencode

import httpx
import jwt
from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from jwt import PyJWKClient

app = FastAPI(title="TaskFlow - Keycloak Auth Demo", version="1.0.0")
templates = Jinja2Templates(directory="templates")

KEYCLOAK_PUBLIC_URL = os.getenv("KEYCLOAK_PUBLIC_URL", "http://localhost:8080").rstrip("/")
KEYCLOAK_INTERNAL_URL = os.getenv("KEYCLOAK_INTERNAL_URL", "http://keycloak:8080").rstrip("/")
KEYCLOAK_REALM = os.getenv("KEYCLOAK_REALM", "distribuidas-realm")
KEYCLOAK_CLIENT_ID = os.getenv("KEYCLOAK_CLIENT_ID", "taskflow-app")
KEYCLOAK_CLIENT_SECRET = os.getenv("KEYCLOAK_CLIENT_SECRET", "taskflow-secret-2026")
APP_BASE_URL = os.getenv("APP_BASE_URL", "http://localhost:8000").rstrip("/")
SESSION_SECRET = os.getenv("SESSION_SECRET", "taskflow-distribuidas-session-2026")

serializer = URLSafeTimedSerializer(SESSION_SECRET)
jwks_client = PyJWKClient(
    f"{KEYCLOAK_INTERNAL_URL}/realms/{KEYCLOAK_REALM}/protocol/openid-connect/certs"
)

TASKS = [
    {"id": 1, "title": "Configurar Realm y Cliente OIDC en Keycloak", "owner": "admin", "done": True, "created_at": "2026-12-12 10:00"},
    {"id": 2, "title": "Integrar flujo Authorization Code con FastAPI", "owner": "usuario", "done": True, "created_at": "2026-12-12 11:30"},
    {"id": 3, "title": "Validar control de acceso basado en roles (RBAC)", "owner": "usuario", "done": False, "created_at": "2026-12-12 14:15"},
]
NEXT_ID = 4


def get_current_user(request: Request) -> dict | None:
    token = request.cookies.get("taskflow_session")
    if not token:
        return None
    try:
        return serializer.loads(token, max_age=3600 * 4)
    except (BadSignature, SignatureExpired):
        return None


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    return templates.TemplateResponse("index.html", {"request": request, "user": user})


@app.get("/login")
async def login():
    state = secrets.token_urlsafe(16)
    params = urlencode(
        {
            "client_id": KEYCLOAK_CLIENT_ID,
            "response_type": "code",
            "scope": "openid profile email",
            "redirect_uri": f"{APP_BASE_URL}/callback",
            "state": state,
        }
    )
    auth_url = f"{KEYCLOAK_PUBLIC_URL}/realms/{KEYCLOAK_REALM}/protocol/openid-connect/auth?{params}"
    response = RedirectResponse(url=auth_url, status_code=302)
    response.set_cookie("oauth_state", state, httponly=True, max_age=300, samesite="lax")
    return response


@app.get("/callback")
async def callback(request: Request, code: str | None = None, state: str | None = None, error: str | None = None):
    if error:
        raise HTTPException(status_code=400, detail=f"Error de autenticación en Keycloak: {error}")
    expected_state = request.cookies.get("oauth_state")
    if not code or not state or state != expected_state:
        raise HTTPException(status_code=400, detail="Estado OAuth inválido o código faltante")

    token_url = f"{KEYCLOAK_INTERNAL_URL}/realms/{KEYCLOAK_REALM}/protocol/openid-connect/token"
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            token_url,
            data={
                "grant_type": "authorization_code",
                "client_id": KEYCLOAK_CLIENT_ID,
                "client_secret": KEYCLOAK_CLIENT_SECRET,
                "code": code,
                "redirect_uri": f"{APP_BASE_URL}/callback",
            },
        )
    if resp.status_code != 200:
        raise HTTPException(status_code=502, detail=f"Error al intercambiar token con Keycloak: {resp.text}")

    tokens = resp.json()
    access_token = tokens["access_token"]
    id_token = tokens.get("id_token", "")

    signing_key = jwks_client.get_signing_key_from_jwt(access_token)
    claims = jwt.decode(
        access_token,
        signing_key.key,
        algorithms=["RS256"],
        options={"verify_aud": False},
    )

    roles = claims.get("realm_access", {}).get("roles", [])
    app_roles = [r for r in roles if r in ("admin", "user")]

    user_session = {
        "sub": claims.get("sub"),
        "username": claims.get("preferred_username"),
        "name": claims.get("name") or claims.get("preferred_username"),
        "email": claims.get("email", ""),
        "roles": app_roles,
        "all_roles": roles,
        "iss": claims.get("iss"),
        "exp": claims.get("exp"),
        "id_token": id_token,
    }

    response = RedirectResponse(url="/dashboard", status_code=302)
    response.delete_cookie("oauth_state")
    response.set_cookie(
        "taskflow_session",
        serializer.dumps(user_session),
        httponly=True,
        max_age=3600 * 4,
        samesite="lax",
    )
    return response


@app.get("/logout")
async def logout(request: Request):
    user = get_current_user(request)
    params = {"post_logout_redirect_uri": f"{APP_BASE_URL}/", "client_id": KEYCLOAK_CLIENT_ID}
    if user and user.get("id_token"):
        params["id_token_hint"] = user["id_token"]
    logout_url = f"{KEYCLOAK_PUBLIC_URL}/realms/{KEYCLOAK_REALM}/protocol/openid-connect/logout?{urlencode(params)}"
    response = RedirectResponse(url=logout_url, status_code=302)
    response.delete_cookie("taskflow_session")
    return response


@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    return templates.TemplateResponse(
        "dashboard.html",
        {"request": request, "user": user, "tasks": TASKS},
    )


@app.post("/tasks")
async def create_task(request: Request, title: str = Form(...)):
    global NEXT_ID
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    TASKS.append(
        {
            "id": NEXT_ID,
            "title": title.strip(),
            "owner": user["username"],
            "done": False,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }
    )
    NEXT_ID += 1
    return RedirectResponse(url="/dashboard", status_code=303)


@app.post("/tasks/{task_id}/toggle")
async def toggle_task(request: Request, task_id: int):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    for task in TASKS:
        if task["id"] == task_id:
            task["done"] = not task["done"]
            break
    return RedirectResponse(url="/dashboard", status_code=303)


@app.get("/admin", response_class=HTMLResponse)
async def admin_panel(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    if "admin" not in user.get("roles", []):
        return templates.TemplateResponse(
            "forbidden.html",
            {"request": request, "user": user, "required_role": "admin"},
            status_code=403,
        )
    return templates.TemplateResponse(
        "admin.html",
        {"request": request, "user": user, "tasks": TASKS},
    )


@app.post("/admin/tasks/{task_id}/delete")
async def delete_task(request: Request, task_id: int):
    global TASKS
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    if "admin" not in user.get("roles", []):
        return templates.TemplateResponse(
            "forbidden.html",
            {"request": request, "user": user, "required_role": "admin"},
            status_code=403,
        )
    TASKS = [t for t in TASKS if t["id"] != task_id]
    return RedirectResponse(url="/admin", status_code=303)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "taskflow-web"}
