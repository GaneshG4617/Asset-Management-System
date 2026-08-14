from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.routers import assets, auth, dashboard, employees, lifecycle, reports, vendors
from app.seed import run_seed

settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Tables/constraints come from backend/schema.sql — run that before first start.
    db = SessionLocal()
    try:
        run_seed(db)
    finally:
        db.close()
    yield


app = FastAPI(title="Asset Tracking System", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(employees.router)
app.include_router(vendors.router)
app.include_router(assets.router)
app.include_router(lifecycle.router)
app.include_router(dashboard.router)
app.include_router(reports.router)


@app.get("/api/health")
def health():
    return {"status": "ok"}
