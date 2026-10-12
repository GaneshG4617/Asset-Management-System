"""Daily recording of health changes caused only by time passing.

Actions (assign, repair, edit, ...) record health straight away. An asset that ages
past a threshold changes level with no action at all, so this job checks every asset
once a day. Reading a page never writes history.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from datetime import datetime, time, timedelta

from sqlalchemy.orm import Session

from app.services.asset_health import SYSTEM_ACTOR, sync_asset_health

logger = logging.getLogger(__name__)

# Shortly after midnight, so a change is dated the day it happened.
DAILY_RUN_AT = time(hour=0, minute=15)


def seconds_until_next_run(now: datetime, run_at: time = DAILY_RUN_AT) -> float:
    target = datetime.combine(now.date(), run_at, tzinfo=now.tzinfo)
    if target <= now:
        target += timedelta(days=1)
    return (target - now).total_seconds()


def run_health_sync_once(session_factory: Callable[[], Session]) -> int:
    """Check every asset and log any health change as System. Never raises."""
    try:
        db = session_factory()
    except Exception:  # noqa: BLE001 - a missed day is retried on the next run
        logger.exception("Daily health sync could not open a database session")
        return 0
    try:
        return sync_asset_health(db, performed_by=SYSTEM_ACTOR)
    except Exception:  # noqa: BLE001
        logger.exception("Daily health sync failed")
        return 0
    finally:
        db.close()


async def run_daily_health_sync(session_factory: Callable[[], Session]) -> None:
    """Run forever, once a day, until the task is cancelled at shutdown."""
    while True:
        await asyncio.sleep(seconds_until_next_run(datetime.now()))
        written = await asyncio.to_thread(run_health_sync_once, session_factory)
        if written:
            logger.info("Daily health sync recorded %s change(s)", written)
