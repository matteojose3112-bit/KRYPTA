from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/health", summary="Health check")
async def health_check() -> dict[str, str]:
    """Return process health; dependency readiness checks arrive with persistence."""
    return {"status": "ok", "service": "krypta-api"}
