"""ArthaLens REST API.  Run:  uvicorn backend.main:app --reload  (docs at /docs)"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.config import get_settings
from backend.deps import init_backend_db
from backend.routers import analytics, auth, ml, transactions, uploads


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_backend_db()
    yield


app = FastAPI(
    title="ArthaLens API",
    version="2.0.0",
    description="Personal finance intelligence: statement ingestion, categorization, "
                "recurring-payment and anomaly detection.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(get_settings().cors_origins),
    allow_methods=["*"],
    allow_headers=["*"],
)
for r in (auth.router, analytics.router, transactions.router, uploads.router, ml.router):
    app.include_router(r)


@app.get("/health", tags=["meta"])
def health():
    return {"status": "ok"}
