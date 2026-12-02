"""Gunicorn config, picked up automatically by `gunicorn app:app` on Render.

Runs `flask db upgrade` once in the master process before any worker
starts, so every deploy applies pending Alembic migrations by itself.
If the upgrade fails, gunicorn exits, the new deploy fails, and Render
keeps the previous deploy live (old code on the old schema).

Migrations must stay additive / backward compatible, since the old
deploy keeps serving traffic until the new one is up.

Set SKIP_DB_UPGRADE_ON_START=1 to turn this off.
"""
import os
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))


def on_starting(server):
    if os.environ.get("SKIP_DB_UPGRADE_ON_START") == "1":
        server.log.info("db upgrade on start: skipped (SKIP_DB_UPGRADE_ON_START=1)")
        return
    server.log.info("db upgrade on start: running flask db upgrade")
    subprocess.run(
        [sys.executable, "-m", "flask", "--app", "app:app", "db", "upgrade"],
        cwd=_HERE,
        check=True,
    )
    server.log.info("db upgrade on start: done")
