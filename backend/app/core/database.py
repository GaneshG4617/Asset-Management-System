from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings
from app.core.database_safety import enforce_runtime_database

settings = get_settings()
enforce_runtime_database(settings.db_host, settings.db_name, settings.app_env, settings.secret_key)
database_url = settings.database_url

if database_url.startswith("sqlite"):
    raise RuntimeError(
        "SQLite is no longer supported. Set DB_HOST, DB_PORT, DB_NAME, DB_USER, "
        "and DB_PASSWORD in backend/.env for PostgreSQL."
    )

engine = create_engine(
    database_url,
    pool_pre_ping=True,
    # Drop connections that have sat through a database or network interruption.
    pool_recycle=1800,
    connect_args={"connect_timeout": 5},
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
