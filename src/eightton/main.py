"""Eightton Persona Service - Standalone FastAPI Application."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from eightton.config import settings
from eightton.util.database import connect_to_mongodb, close_mongodb_connection

# Configure logging
logging.basicConfig(
    level=logging.DEBUG if settings.debug else logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    logger.info("Starting Eightton Persona Service...")
    await connect_to_mongodb()
    logger.info("Connected to MongoDB")

    yield

    logger.info("Shutting down Eightton Persona Service...")
    await close_mongodb_connection()
    logger.info("Disconnected from MongoDB")


def create_app() -> FastAPI:
    """Create FastAPI application for persona service."""
    from eightton.api.persona import router as persona_router

    app = FastAPI(
        title="Eightton Persona Service",
        version=settings.app_version,
        description=(
            "Eightton Persona Service - "
            "Review learning and context retrieval for AI-assisted development. "
            "Stores HITL review records, provides RAG-based context search, "
            "and extracts development rules from accumulated feedback."
        ),
        lifespan=lifespan,
    )

    # CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Include persona router
    app.include_router(persona_router)

    @app.get("/health")
    async def health():
        return {"status": "ok", "service": "eightton-persona"}

    @app.get("/")
    async def root():
        return {
            "name": "Eightton Persona Service",
            "version": settings.app_version,
            "status": "running",
            "endpoints": {
                "persona": "/persona",
            },
        }

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "eightton.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
    )
