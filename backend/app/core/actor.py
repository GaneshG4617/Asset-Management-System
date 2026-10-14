"""Who is acting in the current request, for history and the activity log.

A small ASGI middleware reads the signed-in account from the bearer token and keeps it
for the rest of the request, so every history entry written while handling it records
the account without each action passing it along. Authentication itself still happens
in get_current_user: a request whose token is not accepted never writes anything.
Work outside a request (the daily health job) has no actor and is recorded as System.
"""

from __future__ import annotations

from contextvars import ContextVar

from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.security import decode_access_token

_current_actor: ContextVar[str | None] = ContextVar("current_actor", default=None)


def current_actor_email() -> str | None:
    return _current_actor.get()


def _bearer_email(scope: Scope) -> str | None:
    for name, value in scope.get("headers", []):
        if name == b"authorization":
            text = value.decode("latin-1")
            if text[:7].lower() == "bearer ":
                payload = decode_access_token(text[7:].strip())
                # Reset tokens and other purpose tokens never identify an actor.
                if payload and not payload.get("purpose"):
                    sub = payload.get("sub")
                    return sub if isinstance(sub, str) else None
            return None
    return None


class ActorMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        token = _current_actor.set(_bearer_email(scope))
        try:
            await self.app(scope, receive, send)
        finally:
            _current_actor.reset(token)
