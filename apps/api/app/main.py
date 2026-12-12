import logging
import re
import time
from pathlib import Path
from uuid import uuid4
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from app.api.activities import router as activities_router
from app.api.auth import router as auth_router
from app.api.automations import router as automations_router
from app.api.deals import router as deals_router
from app.api.campaigns import router as campaigns_router
from app.api.customer_timeline import router as customer_timeline_router
from app.api.customers import router as customers_router
from app.api.dashboard import router as dashboard_router
from app.api.health import router as health_router
from app.api.integrations import router as integrations_router
from app.api.gmail import router as gmail_router
from app.api.leads import router as leads_router
from app.api.quotes import router as quotes_router
from app.api.tickets import router as tickets_router
from app.api.workspaces import router as workspaces_router
from app.core.config import settings
from app.core.logging import configure_logging

configure_logging()
logger = logging.getLogger("krypta.http")

app = FastAPI(title=settings.app_name, description="KRYPTA business operations platform API", version="0.9.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Workspace-ID", "X-Request-ID"],
    expose_headers=["X-Request-ID"],
)
@app.middleware("http")
async def request_logging_middleware(request: Request, call_next):
    supplied_id = request.headers.get("X-Request-ID", "")
    request_id = supplied_id if re.fullmatch(r"[A-Za-z0-9._-]{1,64}", supplied_id) else str(uuid4())
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        route = getattr(request.scope.get("route"), "path", "unmatched")
        logger.exception(
            "http.request.failed",
            extra={"event": "http.request.failed", "request_id": request_id,
                   "method": request.method, "route": route, "status_code": 500,
                   "duration_ms": round((time.perf_counter() - started) * 1000, 2)},
        )
        raise

    route = getattr(request.scope.get("route"), "path", "unmatched")
    duration_ms = round((time.perf_counter() - started) * 1000, 2)
    logger.info(
        "http.request.completed",
        extra={"event": "http.request.completed", "request_id": request_id,
               "method": request.method, "route": route, "status_code": response.status_code,
               "duration_ms": duration_ms},
    )
    response.headers["X-Request-ID"] = request_id
    return response


for router in (health_router, auth_router, workspaces_router, leads_router, deals_router, activities_router, dashboard_router, integrations_router, gmail_router, automations_router, tickets_router, quotes_router, campaigns_router, customer_timeline_router, customers_router):
    app.include_router(router, prefix=settings.api_v1_prefix)


WEB_DIST = Path(__file__).resolve().parents[1].parent / "web" / "dist"
WEB_ASSETS = WEB_DIST / "assets"

if WEB_ASSETS.is_dir():
    app.mount("/assets", StaticFiles(directory=WEB_ASSETS), name="web-assets")


@app.get("/", include_in_schema=False)
async def root():
    index_file = WEB_DIST / "index.html"
    if index_file.is_file():
        return FileResponse(index_file)
    return {"name": settings.app_name, "docs": "/docs"}


@app.get("/{full_path:path}", include_in_schema=False)
async def web_app_fallback(full_path: str):
    if full_path == settings.api_v1_prefix.lstrip("/") or full_path.startswith(settings.api_v1_prefix.lstrip("/") + "/"):
        raise HTTPException(status_code=404, detail="Not Found")
    index_file = WEB_DIST / "index.html"
    if not index_file.is_file():
        return {"detail": "Not Found"}
    requested_file = (WEB_DIST / full_path).resolve()
    try:
        requested_file.relative_to(WEB_DIST.resolve())
    except ValueError:
        return FileResponse(index_file)
    if requested_file.is_file():
        return FileResponse(requested_file)
    return FileResponse(index_file)
