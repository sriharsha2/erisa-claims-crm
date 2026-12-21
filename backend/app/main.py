"""ERISA Recovery — mini claims CRM (FastAPI backend).

Run with:  uvicorn app.main:app --reload
from the backend/ directory. The SQLite database is created on first run;
demo analysts and the sample CSVs are seeded automatically when the
database is empty (see seed.py).
"""

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from . import config, seed
from .database import engine
from .models import Base
from .routes import router


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    seed.ensure_demo_analysts()
    if config.AUTO_SEED_SAMPLE:
        seed.import_sample_data_if_empty()
    yield


app = FastAPI(
    title="ERISA Recovery — Mini Claims CRM",
    description=(
        "Work queue, claim detail, activity log, status changes and a "
        "recovery dashboard for hospital claims. AI summaries are served "
        "through any OpenAI Chat Completions compatible server."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",  # Vite dev server
        "http://127.0.0.1:5173",
        "http://localhost:4173",  # Vite preview
        "http://127.0.0.1:4173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router, prefix="/api")


@app.get("/api/health")
def health():
    return {"status": "ok"}


# Serve the built frontend (frontend/dist) from the same origin when it
# exists, so the whole app can run from one command in production.
_frontend_dist = os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "dist")
if os.path.isdir(_frontend_dist):
    app.mount("/", StaticFiles(directory=_frontend_dist, html=True), name="frontend")
