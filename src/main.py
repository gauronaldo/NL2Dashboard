from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from src.api.dashboard_lab import router as lab_router
from src.api.dashboard_mvp import router as dashboard_router
from src.api.routes import router
from src.api.workspace import router as workspace_router
from src.config import get_settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    if settings.app_env == "production":
        raise RuntimeError("Public deployment is disabled until email verification and persistent LLM quotas are implemented and verified.")
    print(f"Starting {settings.app_name} in {settings.app_env} mode")
    yield
    print("Shutting down...")


app = FastAPI(
    title="AI20K Agent",
    description="AI Agent built with LangGraph",
    version="1.0.0",
    lifespan=lifespan,
)

settings = get_settings()


@app.middleware("http")
async def enforce_public_origin(request: Request, call_next):
    if settings.app_env == "production" and request.method not in {"GET", "HEAD", "OPTIONS"}:
        origins = {origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()}
        if request.headers.get("origin") not in origins:
            return JSONResponse(status_code=403, content={"detail": {"message": "Nguồn yêu cầu không được phép."}})
    return await call_next(request)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(workspace_router, prefix="/api/v1")
if settings.app_env != "production":
    app.include_router(router, prefix="/api/v1")
    app.include_router(dashboard_router, prefix="/api/v1")
    app.include_router(lab_router, prefix="/api/v1")
    app.mount("/demo", StaticFiles(directory="demo", html=True), name="demo")


@app.get("/health")
async def health():
    return {"status": "ok", "env": settings.app_env}
