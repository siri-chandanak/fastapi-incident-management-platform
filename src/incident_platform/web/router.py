from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

PACKAGE_DIR = Path(__file__).resolve().parents[1]

templates = Jinja2Templates(directory=PACKAGE_DIR / "templates")

router = APIRouter(
    include_in_schema=False,
)


PAGE_HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self'; "
        "img-src 'self' blob:; "
        "connect-src 'self'; "
        "base-uri 'none'; "
        "object-src 'none'; "
        "frame-ancestors 'none'; "
        "form-action 'self'"
    ),
}


def render_auth(
    request: Request,
    mode: str,
    title: str,
) -> HTMLResponse:

    return templates.TemplateResponse(
        request=request,
        name="auth.html",
        context={
            "mode": mode,
            "title": title,
        },
        headers=PAGE_HEADERS,
    )


@router.get("/")
async def home():
    return RedirectResponse(
        url="/dashboard",
        status_code=303,
    )


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return render_auth(
        request,
        "login",
        "Sign in",
    )


@router.get("/register", response_class=HTMLResponse)
async def register_page(request: Request):
    return render_auth(
        request,
        "register",
        "Create account",
    )


@router.get("/forgot-password", response_class=HTMLResponse)
async def forgot_password_page(request: Request):
    return render_auth(
        request,
        "forgot",
        "Forgot password",
    )


@router.get("/reset-password", response_class=HTMLResponse)
async def reset_password_page(request: Request):
    return render_auth(
        request,
        "reset",
        "Reset password",
    )


@router.get("/dashboard", response_class=HTMLResponse)
async def dashboard_page(request: Request):

    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "title": "Incident dashboard",
            "authenticated_shell": True,
        },
        headers=PAGE_HEADERS,
    )


@router.get(
    "/incidents/{incident_id}",
    response_class=HTMLResponse,
)
async def incident_detail_page(
    request: Request,
    incident_id: UUID,
):

    return templates.TemplateResponse(
        request=request,
        name="incident.html",
        context={
            "title": "Incident details",
            "incident_id": str(incident_id),
            "authenticated_shell": True,
        },
        headers=PAGE_HEADERS,
    )


@router.get("/admin/users", response_class=HTMLResponse)
async def admin_users_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="users.html",
        context={
            "title": "User management",
            "authenticated_shell": True,
        },
        headers=PAGE_HEADERS,
    )
