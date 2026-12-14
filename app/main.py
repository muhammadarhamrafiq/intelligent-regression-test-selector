from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.v1.endpoints.selection import router as selection_router
from app.core.database import init_db
from app.core.settings import settings


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
    await init_db()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version="0.1.0",
    description="Change-Aware Intelligent Regression Test Selector (Phase 1A)",
    lifespan=lifespan,
)

app.include_router(selection_router, prefix="/api/v1")
