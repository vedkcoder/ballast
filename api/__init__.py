from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.routes import health, run, sessions


def create_app() -> FastAPI:
    app = FastAPI(title="Ballast API", version="0.1.0")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router)
    app.include_router(run.router)
    app.include_router(sessions.router)

    return app


app = create_app()
