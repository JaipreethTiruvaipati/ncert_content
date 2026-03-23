from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from config import settings
from db.database import create_all_tables
from api.routes import health, catalog, chapters, subconcepts, questions, pipeline


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize DB tables on startup."""
    settings.ensure_dirs()
    await create_all_tables()
    yield


app = FastAPI(
    title="Acadza API",
    description="NCERT AI Learning Platform for Classes 8–10",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.ALLOWED_ORIGINS.split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve NCERT images as static files at /images
images_path = Path(settings.IMAGES_PATH)
images_path.mkdir(parents=True, exist_ok=True)
app.mount("/images", StaticFiles(directory=str(images_path)), name="images")

# Include all routers
app.include_router(health.router, tags=["Health"])
app.include_router(catalog.router, prefix="/api", tags=["Catalog"])
app.include_router(chapters.router, prefix="/api", tags=["Chapters"])
app.include_router(subconcepts.router, prefix="/api", tags=["Subconcepts"])
app.include_router(questions.router, prefix="/api", tags=["Questions"])
app.include_router(pipeline.router, prefix="/api", tags=["Pipeline"])


@app.get("/")
async def root():
    return {
        "service": "Acadza API",
        "status": "running",
        "version": "1.0.0",
        "docs": "/docs",
    }
