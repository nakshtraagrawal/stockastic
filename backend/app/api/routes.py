"""FastAPI routes, prefix /api."""
from fastapi import APIRouter

from app.settings import get_settings

router = APIRouter(prefix="/api")


@router.get("/health")
def health():
    s = get_settings()
    return {"status": "ok", "data_mode": s.data_mode, "llm_provider": s.llm_provider}
