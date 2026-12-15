"""FastAPI application factory."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .api.routes import API_VERSION, router
from .core.config import settings
from .core.paths import frontend_dist


def create_app() -> FastAPI:
    app = FastAPI(
        title="RTL Visualizer API",
        version=API_VERSION,
        description=(
            "Elaboração estrutural de RTL Verilog/SystemVerilog com rastreabilidade. "
            "A síntese lógica só é reportada quando um sintetizador real está "
            "instalado."
        ),
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.allowed_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type"],
        max_age=600,
    )

    @app.middleware("http")
    async def harden(request: Request, call_next):
        length = request.headers.get("content-length")
        if length and length.isdigit() and int(length) > settings.max_request_bytes:
            return JSONResponse(
                status_code=413, content={"detail": "request body too large"}
            )
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    app.include_router(router)

    # When the frontend has been built (npm run build), serve it from the same
    # origin as the API: one process, one port, no Vite proxy needed.
    dist = frontend_dist()
    if dist is not None:
        app.mount("/", StaticFiles(directory=str(dist), html=True), name="frontend")
    return app


app = create_app()
