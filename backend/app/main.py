from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app.core.config import get_settings
from app.core.database import SessionLocal, engine
from app.routers import assets, auth, dashboard, employees, lifecycle, reports, users, vendors
from app.seed import run_seed

settings = get_settings()

DB_UNAVAILABLE_DETAIL = "Database is unavailable (503). PostgreSQL is not reachable right now."


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Tables/constraints come from backend/schema.sql — run that before first start.
    db = SessionLocal()
    try:
        run_seed(db)
    except OperationalError:
        print(
            f"[startup] Cannot reach PostgreSQL at {settings.db_host}:{settings.db_port}. "
            "The API will start, but login and data calls will fail until the database is reachable."
        )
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


@app.exception_handler(OperationalError)
async def database_unavailable_handler(_request: Request, _exc: OperationalError):
    return JSONResponse(status_code=503, content={"detail": DB_UNAVAILABLE_DETAIL})


app.include_router(auth.router)
app.include_router(users.router)
app.include_router(employees.router)
app.include_router(vendors.router)
app.include_router(assets.router)
app.include_router(lifecycle.router)
app.include_router(dashboard.router)
app.include_router(reports.router)


@app.get("/api/health")
def health():
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except OperationalError:
        return JSONResponse(status_code=503, content={"detail": DB_UNAVAILABLE_DETAIL})
    return {"status": "ok", "database": "up"}
