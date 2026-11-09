"""Free-text guard: software records never hold credentials."""

from __future__ import annotations

import re
from collections.abc import Mapping

from fastapi import HTTPException

# Well-known credential prefixes followed by a token, plus pasted private keys.
_SECRET = re.compile(
    r"(?<![A-Za-z0-9])(?:sk-ant-|sk-|ghp_|gho_|ghu_|ghs_|ghr_|github_pat_|xox[abposr]-)"
    r"[A-Za-z0-9_\-]{8,}"
    r"|(?<![A-Za-z0-9])AKIA[A-Z0-9]{8,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"
)


def looks_like_secret(value: str | None) -> bool:
    return bool(value) and _SECRET.search(value) is not None


def reject_secret_like(fields: Mapping[str, str | None]) -> None:
    """400 when any free-text field looks like an API key or token."""
    for label, value in fields.items():
        if looks_like_secret(value):
            raise HTTPException(
                status_code=400,
                detail=(
                    f"{label} looks like it contains a secret or API key. "
                    "Do not store credentials in software records."
                ),
            )
