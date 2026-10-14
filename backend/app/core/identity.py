"""One spelling for every email address stored or looked up by the API."""

from __future__ import annotations


def normalize_email(value: str) -> str:
    return (value or "").strip().casefold()
