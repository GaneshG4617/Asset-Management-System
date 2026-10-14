from datetime import datetime

from sqlalchemy import DateTime, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class AuditEvent(Base):
    """Account activity: sign-ins, sign-outs, password changes, account and permission changes."""

    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
    action: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    # The signed-in account that acted; None for anonymous attempts (failed sign-in).
    actor_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # The account acted on, or the email that was tried.
    target: Mapped[str | None] = mapped_column(String(255), nullable=True)
    details: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    client: Mapped[str | None] = mapped_column(String(64), nullable=True)
