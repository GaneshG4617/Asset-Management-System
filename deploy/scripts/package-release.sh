#!/usr/bin/env bash
# Package a source release and reject archives that contain secrets or generated files.
# Usage, from anywhere:
#   deploy/scripts/package-release.sh
#   deploy/scripts/package-release.sh --self-test
#   deploy/scripts/package-release.sh --check release/Asset-Management-System-<sha>.zip
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ARCHIVE_PY="${SCRIPT_DIR}/release_archive.py"

if [[ ! -f "${ARCHIVE_PY}" ]]; then
  echo "[error] Missing ${ARCHIVE_PY}" >&2
  exit 1
fi

python_works() {
  local candidate="$1"
  [[ -n "${candidate}" ]] || return 1
  [[ "${candidate}" != *WindowsApps* ]] || return 1
  "${candidate}" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1
}

run_archive() {
  local interpreter="$1"
  shift
  exec "${interpreter}" "${ARCHIVE_PY}" "$@"
}

if [[ -n "${PYTHON:-}" ]] && python_works "${PYTHON}"; then
  run_archive "${PYTHON}" "$@"
fi

for name in python3 python; do
  if command -v "${name}" >/dev/null 2>&1; then
    resolved="$(command -v "${name}")"
    if python_works "${resolved}"; then
      run_archive "${resolved}" "$@"
    fi
  fi
done

if command -v py >/dev/null 2>&1 && py -3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1; then
  exec py -3 "${ARCHIVE_PY}" "$@"
fi

echo "[error] Python 3.11 or newer was not found. Install it and run this script again." >&2
exit 1
