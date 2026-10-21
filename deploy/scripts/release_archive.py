#!/usr/bin/env python3
"""Build and validate a source release archive.

The archive contains tracked files plus unignored untracked files. Real
environment files, virtual environments, dependency installs, build output,
caches, uploads, backups, and private keys are rejected. File contents are
never printed.
"""

from __future__ import annotations

import argparse
import io
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ARCHIVE_ROOT = "Asset-Management-System"
ENV_TEMPLATES = {".env.example", ".env.sample", ".env.template"}
FORBIDDEN_SEGMENTS = {
    ".git",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".hypothesis",
    ".tox",
    ".nox",
    "node_modules",
    ".venv",
    "venv",
    "htmlcov",
    ".vite",
    "coverage",
    "e2e-output",
    "playwright-report",
    "test-results",
    "blob-report",
}
FORBIDDEN_SUFFIXES = (
    ".pyc",
    ".pyo",
    ".pyd",
    ".pem",
    ".key",
    ".p12",
    ".pfx",
    ".dump",
    ".sqlite",
    ".sqlite3",
    ".db",
    ".log",
)


def _pem_marker(kind: bytes) -> bytes:
    # Split so this source file does not itself contain a private-key header.
    return b"-----BEGIN " + kind + b"-----"


PRIVATE_KEY_MARKERS = (
    _pem_marker(b"PRIVATE KEY"),
    _pem_marker(b"RSA PRIVATE KEY"),
    _pem_marker(b"OPENSSH PRIVATE KEY"),
    _pem_marker(b"EC PRIVATE KEY"),
    _pem_marker(b"DSA PRIVATE KEY"),
    _pem_marker(b"ENCRYPTED PRIVATE KEY"),
)
SENSITIVE_KEYS = {"DB_PASSWORD", "SECRET_KEY", "ADMIN_PASSWORD", "SMTP_PASSWORD"}
PLACEHOLDERS = {
    "",
    "your_password_here",
    "change-me",
    "change-me-to-a-long-random-string",
    "dev-secret-key",
}
REQUIRED_PATHS = (
    "README.md",
    "start.js",
    "start-vm.js",
    "test.js",
    "launcher/config.js",
    "backend/app/main.py",
    "backend/requirements.txt",
    "backend/pyproject.toml",
    "backend/alembic.ini",
    "backend/.env.example",
    "backend/schema.sql",
    "backend/data/.gitkeep",
    "backend/uploads/.gitkeep",
    "frontend/package.json",
    "frontend/package-lock.json",
    "frontend/.env.example",
    "frontend/public/favicon.svg",
    "deploy/systemd/zz-internal-http.conf",
    "deploy/scripts/package-release.sh",
    "deploy/INTERNAL_HTTP.md",
)


class ReleaseError(Exception):
    """The archive is unsafe or incomplete."""


def classify(relative: str) -> str | None:
    """Return a short reason when this repository-relative path must stay out of a release."""
    rel = relative.replace("\\", "/").strip()
    if rel.startswith("./"):
        rel = rel[2:]
    if not rel or rel.startswith("/") or re.match(r"^[A-Za-z]:", rel):
        return "path is absolute"
    parts = [part for part in rel.split("/") if part != ""]
    if any(part == ".." for part in parts):
        return "path escapes the repository"
    rel = "/".join(parts)
    base = parts[-1]
    if base == ".env" or (base.startswith(".env.") and base not in ENV_TEMPLATES):
        return "real environment file"
    if base in {"credentials.json", "secrets.json", "id_rsa", "id_dsa"}:
        return "credential file"
    if base == ".coverage" or base.startswith(".coverage."):
        return "coverage data"
    if base.endswith(FORBIDDEN_SUFFIXES):
        return "generated or secret-bearing file"
    for segment in parts:
        if segment in FORBIDDEN_SEGMENTS:
            return f"local directory {segment}"
    if rel == "frontend/dist" or rel.startswith("frontend/dist/"):
        return "frontend build output"
    if rel.startswith("backend/backups/"):
        return "database backup"
    if rel.startswith("backend/uploads/") and rel != "backend/uploads/.gitkeep":
        return "uploaded file"
    if rel.startswith("backend/data/") and rel != "backend/data/.gitkeep":
        return "runtime data"
    if rel == "release" or rel.startswith("release/"):
        return "previous release archive"
    return None


def _unquote(value: str) -> str:
    text = value.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in {'"', "'"}:
        return text[1:-1].strip()
    return text


def sensitive_assignments(text: str) -> list[str]:
    """Names of sensitive keys whose values are not empty or a known placeholder."""
    found: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = re.match(r"([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$", stripped)
        if not match:
            continue
        key, raw = match.group(1), _unquote(match.group(2))
        if key in SENSITIVE_KEYS and raw not in PLACEHOLDERS:
            found.append(key)
    return found


def _members(zf: zipfile.ZipFile) -> list[str]:
    names: list[str] = []
    for info in zf.infolist():
        name = info.filename.replace("\\", "/")
        if name.endswith("/"):
            continue
        names.append(name)
    return names


def _relative_members(names: list[str]) -> list[str]:
    prefix = ARCHIVE_ROOT + "/"
    relative: list[str] = []
    for name in names:
        if not name.startswith(prefix) or name == ARCHIVE_ROOT:
            raise ReleaseError(f"archive entry is outside {ARCHIVE_ROOT}/: {name}")
        rel = name[len(prefix) :]
        reason = classify(rel)
        if reason:
            raise ReleaseError(f"forbidden archive entry ({reason}): {ARCHIVE_ROOT}/{rel}")
        relative.append(rel)
    return relative


def validate_zip(path: Path, *, require_complete: bool) -> int:
    """Validate an archive. Returns the file count. Raises ReleaseError on failure."""
    if not path.is_file():
        raise ReleaseError(f"archive was not created: {path}")
    with zipfile.ZipFile(path) as zf:
        bad = zf.testzip()
        if bad:
            raise ReleaseError(f"archive member failed CRC check: {bad}")
        names = _members(zf)
        relative = _relative_members(names)
        if require_complete:
            present = set(relative)
            missing = [item for item in REQUIRED_PATHS if item not in present]
            if missing:
                raise ReleaseError("archive is missing required files: " + ", ".join(missing))
            if not any(item.startswith("backend/alembic/versions/") and item.endswith(".py") for item in present):
                raise ReleaseError("archive is missing Alembic revisions")
        for info in zf.infolist():
            member = info.filename.replace("\\", "/")
            if member.endswith("/"):
                continue
            rel = member.split("/", 1)[1] if "/" in member else member
            data = zf.read(info)
            if any(marker in data for marker in PRIVATE_KEY_MARKERS):
                raise ReleaseError(f"private key material in archive: {ARCHIVE_ROOT}/{rel}")
            base = Path(rel).name
            if base in ENV_TEMPLATES:
                assigned = sensitive_assignments(data.decode("utf-8", errors="replace"))
                if assigned:
                    keys = ", ".join(sorted(set(assigned)))
                    raise ReleaseError(f"{ARCHIVE_ROOT}/{rel} assigns non-placeholder values for: {keys}")
    return len(names)


def safe_extract(path: Path, dest: Path) -> None:
    with zipfile.ZipFile(path) as zf:
        for info in zf.infolist():
            name = info.filename.replace("\\", "/")
            if name.startswith("/") or re.match(r"^[A-Za-z]:", name) or ".." in name.split("/"):
                raise ReleaseError(f"unsafe archive path: {name}")
        zf.extractall(dest)


def assert_single_root(dest: Path) -> None:
    entries = [item for item in dest.iterdir()]
    if len(entries) != 1 or not entries[0].is_dir() or entries[0].name != ARCHIVE_ROOT:
        found = ", ".join(item.name for item in entries) or "(empty)"
        raise ReleaseError(f"archive must extract to a single {ARCHIVE_ROOT}/ directory, found: {found}")


def git_output(root: Path, args: list[str]) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=root,
        check=True,
        capture_output=True,
    )
    return result.stdout.decode("utf-8")


def collect_files(root: Path) -> list[str]:
    raw = git_output(root, ["ls-files", "-z", "--cached", "--others", "--exclude-standard"])
    files = []
    for item in raw.split("\0"):
        if not item:
            continue
        reason = classify(item)
        if reason:
            raise ReleaseError(f"refusing to package {item} ({reason})")
        source = root / item
        if not source.is_file():
            continue
        files.append(item.replace("\\", "/"))
    if not files:
        raise ReleaseError("git produced no files to package")
    return files


def write_zip(root: Path, files: list[str], destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        destination.unlink()
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel in files:
            zf.write(root / rel, f"{ARCHIVE_ROOT}/{rel}")


def package(root: Path, output: Path | None) -> int:
    files = collect_files(root)
    sha = git_output(root, ["rev-parse", "--short", "HEAD"]).strip() or "unknown"
    destination = output or (root / "release" / f"{ARCHIVE_ROOT}-{sha}.zip")
    write_zip(root, files, destination)
    try:
        count = validate_zip(destination, require_complete=True)
        with tempfile.TemporaryDirectory() as temp:
            extracted = Path(temp)
            safe_extract(destination, extracted)
            assert_single_root(extracted)
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    dirty = git_output(root, ["status", "--porcelain"]).strip()
    print(f"Archive: {destination}")
    print(f"Bytes: {destination.stat().st_size}")
    print(f"Files: {count}")
    print(f"Top-level: {ARCHIVE_ROOT}")
    print("Forbidden-content check: passed")
    if dirty:
        print("Working tree has uncommitted changes. Those unignored files are included.")
    return 0


def self_test() -> int:
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)

        def make(name: str, members: dict[str, bytes]) -> Path:
            target = folder / name
            with zipfile.ZipFile(target, "w") as zf:
                for member, payload in members.items():
                    zf.writestr(member, payload)
            return target

        cases = [
            ("real-env", {f"{ARCHIVE_ROOT}/backend/.env": b"DB_PASSWORD=secret-value\n"}, "real environment file"),
            ("git-dir", {f"{ARCHIVE_ROOT}/.git/config": b"[core]\n"}, "local directory .git"),
            ("modules", {f"{ARCHIVE_ROOT}/frontend/node_modules/left-pad/index.js": b"module.exports=1\n"}, "node_modules"),
            ("venv", {f"{ARCHIVE_ROOT}/backend/.venv/Scripts/python.exe": b"not-a-real-binary"}, ".venv"),
            ("dist", {f"{ARCHIVE_ROOT}/frontend/dist/index.html": b"<html></html>"}, "frontend build output"),
            ("pem-name", {f"{ARCHIVE_ROOT}/deploy/server.pem": b"not-a-key\n"}, "generated or secret-bearing file"),
            ("key", {f"{ARCHIVE_ROOT}/deploy/notes.txt": _pem_marker(b"PRIVATE KEY") + b"\nabc\n"}, "private key"),
            (
                "placeholder",
                {f"{ARCHIVE_ROOT}/backend/.env.example": b"DB_PASSWORD=not-a-placeholder\n"},
                "non-placeholder",
            ),
        ]
        for label, members, expected in cases:
            archive = make(f"{label}.zip", members)
            try:
                validate_zip(archive, require_complete=False)
            except ReleaseError as exc:
                if expected not in str(exc):
                    raise ReleaseError(f"{label} failed with an unexpected reason: {exc}") from exc
            else:
                raise ReleaseError(f"{label} was accepted")

        good = make(
            "good.zip",
            {
                f"{ARCHIVE_ROOT}/README.md": b"ok\n",
                f"{ARCHIVE_ROOT}/backend/.env.example": b"DB_PASSWORD=your_password_here\nSECRET_KEY=\n",
            },
        )
        count = validate_zip(good, require_complete=False)
        if count != 2:
            raise ReleaseError(f"expected 2 files in the clean sample, found {count}")
        with tempfile.TemporaryDirectory() as extracted_dir:
            safe_extract(good, Path(extracted_dir))
            assert_single_root(Path(extracted_dir))

        outside = make("outside.zip", {"README.md": b"no root\n"})
        try:
            validate_zip(outside, require_complete=False)
        except ReleaseError as exc:
            if "outside" not in str(exc):
                raise
        else:
            raise ReleaseError("an archive without the top-level directory was accepted")
    print("Release archive self-test: passed")
    return 0


def main(argv: list[str] | None = None) -> int:
    if sys.version_info < (3, 11):
        print("[error] Python 3.11 or newer is required.", file=sys.stderr)
        return 1
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true", help="check the rejection rules without packaging this repo")
    parser.add_argument("--check", type=Path, metavar="ARCHIVE", help="validate an existing archive and exit")
    parser.add_argument("--output", type=Path, help="archive path (default: release/<name>-<sha>.zip)")
    parser.add_argument("--root", type=Path, help="repository root (default: two levels above this script)")
    args = parser.parse_args(argv)
    try:
        if args.self_test:
            return self_test()
        if args.check:
            count = validate_zip(args.check, require_complete=True)
            with tempfile.TemporaryDirectory() as temp:
                dest = Path(temp)
                safe_extract(args.check, dest)
                assert_single_root(dest)
            print(f"Archive: {args.check}")
            print(f"Bytes: {args.check.stat().st_size}")
            print(f"Files: {count}")
            print(f"Top-level: {ARCHIVE_ROOT}")
            print("Forbidden-content check: passed")
            return 0
        root = (args.root or Path(__file__).resolve().parents[2]).resolve()
        if not (root / "start.js").is_file():
            raise ReleaseError(f"{root} is not the Asset Management System repository")
        return package(root, args.output)
    except (ReleaseError, subprocess.CalledProcessError, zipfile.BadZipFile, OSError) as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
