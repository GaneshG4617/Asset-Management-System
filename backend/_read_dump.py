import subprocess
from pathlib import Path

from app.backup import _pg_env, find_pg_tool
from app.core.config import get_settings

s = get_settings()
env = _pg_env()
psql = find_pg_tool("psql", s.pg_bin_dir)

r = subprocess.run(
    [
        psql,
        "-d",
        s.db_name,
        "-t",
        "-A",
        "-c",
        "SELECT pg_read_file('/data/asset_tracking.sql');",
    ],
    env=env,
    capture_output=True,
    text=True,
)
text = r.stdout
out = Path("_asset_tracking_dump.sql")
out.write_text(text, encoding="utf-8", errors="replace")
print("wrote", out, "chars", len(text), "stderr", r.stderr[:300] if r.stderr else "")
for needle in ("Lfts", "lfts", "Inspiron 5555", "COPY public.assets", "INSERT INTO"):
    print(needle, text.lower().count(needle.lower()) if needle != "COPY public.assets" else text.count(needle))
