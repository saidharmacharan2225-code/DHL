"""Build the seed snapshot a serverless deployment starts from.

Usage (from backend/):  python scripts/build_snapshot.py [output_dir]

Writes output_dir/sentinel.db and output_dir/model_store/ (default: ./seed). It runs
the normal first boot (migrations, network, users, history, model v1) plus the warm
start, so a cold instance only has to copy two files instead of training for a minute.
"""

import os
import shutil
import sqlite3
import sys
from pathlib import Path

out = Path(sys.argv[1] if len(sys.argv) > 1 else "seed").resolve()
if out.exists():
    shutil.rmtree(out)
out.mkdir(parents=True)
os.environ["SENTINEL_DATABASE_URL"] = f"sqlite:///{(out / 'sentinel.db').as_posix()}"
os.environ["SENTINEL_MODEL_DIR"] = str(out / "model_store")
os.environ.pop("SENTINEL_SEED_SNAPSHOT_DIR", None)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import startup  # noqa: E402

startup()

from app.db.session import engine  # noqa: E402

engine.dispose()
con = sqlite3.connect(out / "sentinel.db")
con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
con.execute("PRAGMA journal_mode=DELETE")
con.execute("VACUUM")
con.close()
for extra in ("sentinel.db-wal", "sentinel.db-shm"):
    (out / extra).unlink(missing_ok=True)
size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
print(f"snapshot written to {out} ({size / 1e6:.1f} MB)")
