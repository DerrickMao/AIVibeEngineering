from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import app.adapters  # noqa: F401  注册所有适配器
from app.api import sources
from app.core.config import get_settings

app = FastAPI(title="PMS", version="0.1.0")

if get_settings().cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

app.include_router(sources.router)


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
