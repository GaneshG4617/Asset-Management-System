import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app.core.config import get_settings
from app.core.database import SessionLocal, engine
from app.routers import assets, auth, dashboard, employees, lifecycle, reports, users, vendors
from app.schema_upgrade import apply_pending_schema
from app.seed import run_seed
from app.services.asset_health import sync_asset_health
from app.services.health_scheduler import run_daily_health_sync
from app.services.locations import sync_open_assignment_locations

settings = get_settings()

DB_UNAVAILABLE_DETAIL = "Database is unavailable (503). PostgreSQL is not reachable right now."


@asynccontextmanager
async def lifespan(_: FastAPI):
    # schema.sql creates a new database. Existing databases receive SQL patches
    # that do not yet have an Alembic revision. Lifecycle columns are owned by
    # revision e8c1a4f2b7d9 and are not added here.
    try:
        apply_pending_schema(engine)
    except OperationalError:
        print(
            f"[startup] Cannot reach PostgreSQL at {settings.db_host}:{settings.db_port}. "
            "The API will start, but login and data calls will fail until the database is reachable."
        )
    else:
        db = SessionLocal()
        try:
            run_seed(db)
            # Silent baseline on first run, then records changes caused by time passing.
            sync_asset_health(db)
            sync_open_assignment_locations(db)
        except OperationalError:
            print(
                f"[startup] Cannot reach PostgreSQL at {settings.db_host}:{settings.db_port}. "
                "The API will start, but login and data calls will fail until the database is reachable."
            )
        finally:
            db.close()
    # Health changes caused only by time passing are recorded once a day.
    health_task = asyncio.create_task(run_daily_health_sync(SessionLocal))
    try:
        yield
    finally:
        health_task.cancel()
        with suppress(asyncio.CancelledError):
            await health_task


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
