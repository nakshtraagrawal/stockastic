"""STOCKASTIC FastAPI app. Run: uvicorn app.main:app --reload (from backend/)."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import scheduler
from app.api.routes import router
from app.settings import get_settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("stockastic")


@asynccontextmanager
async def lifespan(app: FastAPI):
    from app.runtime import activate
    activate()  # mode from .env; fails fast (e.g. DATA_MODE=live without token)
    scheduler.start()
    yield
    scheduler.stop()


app = FastAPI(title="STOCKASTIC", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_origins.split(","),
                   allow_methods=["*"], allow_headers=["*"])
app.include_router(router)
