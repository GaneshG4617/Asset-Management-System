"""Store asset bills and warranty cards in the database."""

from __future__ import annotations

import re
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile
from sqlalchemy.orm import Session, undefer

from app.core.config import get_settings
from app.models.asset import Asset, AssetAttachment

ATTACHMENT_KINDS = frozenset({"BILL", "WARRANTY_CARD"})
ALLOWED_CONTENT_TYPES = {
    "application/pdf": {".pdf"},
    "image/jpeg": {".jpg", ".jpeg"},
    "image/png": {".png"},
    "image/webp": {".webp"},
}
_MAGIC = {
    "application/pdf": (b"%PDF-",),
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/png": (b"\x89PNG\r\n\x1a\n",),
}


_UNSAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")


def _matches_content(content_type: str, data: bytes) -> bool:
    if content_type == "image/webp":
        return len(data) >= 12 and data.startswith(b"RIFF") and data[8:12] == b"WEBP"
    return any(data.startswith(signature) for signature in _MAGIC.get(content_type, ()))


def sanitize_filename(name: str) -> str:
    base = Path(name or "").name
    cleaned = _UNSAFE_NAME.sub("_", base).strip("._")
    return (cleaned[:180] or "file")


def _content_type_for(upload: UploadFile, filename: str) -> str:
    declared = (upload.content_type or "").split(";")[0].strip().lower()
    suffix = Path(filename).suffix.lower()
    if declared in ALLOWED_CONTENT_TYPES and suffix in ALLOWED_CONTENT_TYPES[declared]:
        return declared
    for content_type, suffixes in ALLOWED_CONTENT_TYPES.items():
        if suffix in suffixes:
            return content_type
    raise HTTPException(status_code=400, detail="File must be a PDF, JPG, PNG, or WEBP")


def save_attachment(
    db: Session,
    asset: Asset,
    upload: UploadFile,
    kind: str,
    uploaded_by: str,
) -> AssetAttachment:
    if asset.status == "DUMPED":
        raise HTTPException(status_code=400, detail="Cannot attach files to a dumped asset")
    kind = (kind or "").strip().upper()
    if kind not in ATTACHMENT_KINDS:
        raise HTTPException(status_code=400, detail="Attachment kind must be BILL or WARRANTY_CARD")

    original = sanitize_filename(upload.filename or "file")
    content_type = _content_type_for(upload, original)
    data = upload.file.read()
    if not data:
        raise HTTPException(status_code=400, detail="File is empty")
    max_bytes = get_settings().max_upload_bytes
    if len(data) > max_bytes:
        raise HTTPException(status_code=400, detail="File is larger than 10 MB")
    if not _matches_content(content_type, data):
        raise HTTPException(status_code=400, detail="File contents do not match a PDF, JPG, PNG, or WEBP")

    row = AssetAttachment(
        asset_id=asset.id,
        kind=kind,
        original_filename=original,
        stored_filename=f"{uuid.uuid4().hex}_{original}",
        content_type=content_type,
        size_bytes=len(data),
        file_data=data,
        uploaded_by=uploaded_by,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def load_attachment(db: Session, asset_id: int, attachment_id: int) -> AssetAttachment:
    attachment = (
        db.query(AssetAttachment)
        .options(undefer(AssetAttachment.file_data))
        .filter(AssetAttachment.id == attachment_id, AssetAttachment.asset_id == asset_id)
        .first()
    )
    if not attachment:
        raise HTTPException(status_code=404, detail="Attachment not found")
    if not attachment.file_data:
        raise HTTPException(status_code=404, detail="Attachment file is missing")
    return attachment


def delete_attachment(db: Session, asset: Asset, attachment: AssetAttachment) -> None:
    if asset.status == "DUMPED":
        raise HTTPException(status_code=400, detail="Cannot remove files from a dumped asset")
    db.delete(attachment)
    db.commit()
