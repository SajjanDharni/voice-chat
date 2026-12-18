import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError

from app.agents.routes import router as agents_router
from app.appointments.routes import router as appointments_router
from app.chat.routes import router as chat_router
from app.container import Container, build_container
from app.settings import Settings, get_settings
from app.voice.routes import router as voice_router

logger = logging.getLogger("voice_chat")

ContainerFactory = Callable[[Settings], Container]


def create_app(settings: Settings | None = None, container_factory: ContainerFactory = build_container) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        for name in settings.missing_keys():
            logger.warning("%s is not set; see .env.example", name)
        container = container_factory(settings)
        app.state.container = container
        try:
            yield
        finally:
            await container.aclose()

    app = FastAPI(title="voice-chat", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(agents_router)
    app.include_router(appointments_router)
    app.include_router(chat_router)
    app.include_router(voice_router)

    @app.exception_handler(RedisError)
    async def storage_unavailable(request: Request, error: RedisError) -> JSONResponse:
        logger.error("Redis is unavailable: %s", error)
        return JSONResponse(status_code=503, content={"detail": "Storage is unavailable. Is Redis running?"})

    @app.get("/api/health")
    async def health(request: Request) -> JSONResponse:
        container: Container = request.app.state.container
        try:
            await container.redis.ping()
            redis_ok = True
        except RedisError:
            redis_ok = False
        body = {"status": "ok" if redis_ok else "degraded", "redis": redis_ok, "missing_keys": settings.missing_keys()}
        return JSONResponse(status_code=200 if redis_ok else 503, content=body)

    return app
