"""FastAPI application factory.   uvicorn memorymesh.api.main:app   |   python -m memorymesh serve"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from memorymesh.api.config import Settings
from memorymesh.api.routes import demo, insight, memory
from memorymesh.api.service import MeshService

NO_UI = (
    "<!doctype html><meta charset=utf-8><title>MemoryMesh API</title>"
    '<body style="font:16px system-ui;max-width:42rem;margin:4rem auto;padding:0 1rem">'
    "<h1>MemoryMesh API is running</h1>"
    "<p>The web UI has not been built yet. Run the dev UI with <code>cd frontend &amp;&amp; npm run dev</code>, "
    "or build it with <code>npm run build</code> so this server can host it. "
    'Interactive API docs: <a href="/docs">/docs</a>.</p>'
)


def create_app(settings: Optional[Settings] = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.service = MeshService(settings)
        yield
        app.state.service.flush()

    app = FastAPI(
        title="MemoryMesh",
        version="2.0",
        lifespan=lifespan,
        description="Conflict-aware long-term AI memory: belief revision with provenance.",
    )
    app.add_middleware(
        CORSMiddleware, allow_origins=list(settings.cors_origins), allow_methods=["*"], allow_headers=["*"]
    )
    app.include_router(memory.router)
    app.include_router(demo.router)
    app.include_router(insight.router)

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, exc: HTTPException):
        return JSONResponse({"error": exc.detail}, status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_: Request, exc: RequestValidationError):
        msg = "; ".join(f"{'.'.join(str(x) for x in e['loc'][1:]) or e['loc'][0]}: {e['msg']}" for e in exc.errors())
        return JSONResponse({"error": msg, "detail": jsonable_encoder(exc.errors())}, status_code=422)

    @app.exception_handler(ValueError)
    async def bad_value(_: Request, exc: ValueError):
        return JSONResponse({"error": str(exc)}, status_code=422)

    @app.exception_handler(Exception)
    async def unhandled(_: Request, exc: Exception):
        return JSONResponse({"error": f"{type(exc).__name__}: {exc}"}, status_code=400)

    if (settings.static_dir / "index.html").exists():
        app.mount("/", StaticFiles(directory=settings.static_dir, html=True), name="ui")
    else:

        @app.get("/", include_in_schema=False)
        def root():
            return HTMLResponse(NO_UI)

    return app


app = create_app()
