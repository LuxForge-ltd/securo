"""LuxForge sign-in test fixtures (LuxForge fork, docs/luxforge/adr/0010).

Outside `tests/` so Securo's own suite (testpaths = tests) runs unchanged in its
default sign-in mode. This suite needs its own process, because AUTH_MODE is read
when the app is imported:

    LUXFORGE_TEST_URL=postgresql://postgres@127.0.0.1:55432/postgres \
        uv run pytest luxforge_tests

Two fresh databases per run on that server: Securo's (migrated by
`python -m app.household.migrate upgrade` with AUTH_MODE=luxforge, so Securo's
chain then the sign-in chain) and a sign-in realm prepared by Foundry. The
luxforge package (Foundry) must be installed. All data is synthetic.
"""
from __future__ import annotations

import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
SERVER = os.environ.get("LUXFORGE_TEST_URL") or os.environ.get("POSTGRES_TEST_URL", "")

if not SERVER:
    pytest.skip("LUXFORGE_TEST_URL is not set: these tests need PostgreSQL", allow_module_level=True)
try:
    import foundry.identity  # noqa: F401
except ImportError:  # pragma: no cover - the image without LUXFORGE_SPEC
    pytest.skip("the luxforge package (Foundry) is not installed", allow_module_level=True)

import psycopg2  # noqa: E402  (Foundry's postgres extra brings it)
from sqlalchemy.engine import make_url  # noqa: E402

_RUN = uuid.uuid4().hex[:10]
SECURO_DB = f"lf_securo_{_RUN}"
REALM_DB = f"lf_realm_{_RUN}"


def _plain(url: str, database: str) -> str:
    return make_url(url).set(drivername="postgresql", database=database).render_as_string(hide_password=False)


def _admin(sql: str) -> None:
    connection = psycopg2.connect(_plain(SERVER, make_url(SERVER).database or "postgres"))
    connection.autocommit = True
    try:
        with connection.cursor() as cursor:
            cursor.execute(sql)
    finally:
        connection.close()


_admin(f'CREATE DATABASE "{SECURO_DB}"')
_admin(f'CREATE DATABASE "{REALM_DB}"')
SECURO_URL = make_url(SERVER).set(drivername="postgresql+asyncpg", database=SECURO_DB).render_as_string(hide_password=False)
REALM_URL = _plain(SERVER, REALM_DB)

# Set before anything imports the app: it reads these once.
os.environ["SECRET_KEY"] = "synthetic-test-signing-key-not-for-production"
os.environ["CREDENTIALS_DIRECTORY"] = ""
os.environ["DATABASE_URL"] = SECURO_URL
os.environ["AUTH_MODE"] = "luxforge"
os.environ["LUXFORGE_AUTH_DATABASE_URL"] = REALM_URL

_done = subprocess.run(
    [sys.executable, "-m", "app.household.migrate", "upgrade"],
    cwd=BACKEND, env={**os.environ, "HOUSEHOLD_ENABLED": "false"}, capture_output=True, text=True, timeout=600,
)
if _done.returncode != 0:  # pragma: no cover
    raise RuntimeError(f"migrate upgrade failed:\n{_done.stdout}\n{_done.stderr}")


def pytest_sessionfinish(session, exitstatus):  # noqa: ARG001
    for name in (SECURO_DB, REALM_DB):
        try:
            _admin(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        except Exception:  # pragma: no cover - best effort
            pass
