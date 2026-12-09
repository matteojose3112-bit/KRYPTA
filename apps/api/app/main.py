from fastapi import FastAPI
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

app = FastAPI(title=settings.app_name, description="KRYPTA business operations platform API", version="0.9.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Workspace-ID"],
)
for router in (health_router, auth_router, workspaces_router, leads_router, deals_router, activities_router, dashboard_router, integrations_router, gmail_router, automations_router, tickets_router, quotes_router, campaigns_router, customer_timeline_router, customers_router):
    app.include_router(router, prefix=settings.api_v1_prefix)


@app.get("/", include_in_schema=False)
async def root() -> dict[str, str]:
    return {"name": settings.app_name, "docs": "/docs"}
