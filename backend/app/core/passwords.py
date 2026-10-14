"""Rules for new passwords (account creation, change, reset). Existing passwords keep working."""

from __future__ import annotations

import re

MIN_LENGTH = 8
# bcrypt uses the first 72 bytes and ignores the rest. Reject the extra bytes
# instead of treating two longer passwords as the same password.
MAX_BYTES = 72
PASSWORD_RULES = "At least 8 characters, with at least one letter and one number, and at most 72 bytes."

# Passwords that appear at the top of every leaked-password list.
_COMMON = frozenset(
    {
        "password",
        "password1",
        "password12",
        "password123",
        "passw0rd",
        "p@ssw0rd",
        "p@ssword1",
        "admin123",
        "admin1234",
        "administrator1",
        "welcome1",
        "welcome123",
        "letmein1",
        "qwerty123",
        "qwerty12",
        "abc12345",
        "abcd1234",
        "12345678",
        "123456789",
        "1234567890",
        "11111111",
        "iloveyou1",
        "changeme1",
        "test1234",
        "user1234",
    }
)


def password_problem(password: str, email: str | None = None) -> str | None:
    """Why this password is not acceptable, or None when it is."""
    if len(password) < MIN_LENGTH:
        return f"Password must be at least {MIN_LENGTH} characters."
    if len(password.encode("utf-8")) > MAX_BYTES:
        return f"Password must be at most {MAX_BYTES} bytes."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return "Password must contain at least one letter and one number."
    if password.casefold() in _COMMON:
        return "This password is too common. Choose a less predictable one."
    if email:
        name = email.split("@", 1)[0].casefold()
        # Short names ("raj") are skipped so ordinary words containing them stay allowed.
        if len(name) >= 4 and name in password.casefold():
            return "Password must not contain your email name."
    return None
