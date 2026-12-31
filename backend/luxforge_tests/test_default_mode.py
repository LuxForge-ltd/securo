"""With AUTH_MODE unset, Securo signs people in itself and nothing LuxForge loads (ADR 0004)."""
from __future__ import annotations

import os
import subprocess
import sys

from luxforge_tests.conftest import BACKEND

PROBE = """
import sys
from app.main import app
paths = set(app.openapi()["paths"])
assert "app.luxforge" not in sys.modules, sorted(m for m in sys.modules if m.startswith("app.luxforge"))
assert "foundry" not in sys.modules
for path in ("/api/auth/login", "/api/auth/register", "/api/setup/status", "/api/auth/forgot-password"):
    assert path in paths, path
from app.core.auth_policy import local_auth_enabled
assert local_auth_enabled()
print("securo sign-in")
"""


def test_default_mode_is_securo_sign_in_unchanged():
    env = {key: value for key, value in os.environ.items() if key not in ("AUTH_MODE", "LUXFORGE_AUTH_DATABASE_URL")}
    done = subprocess.run([sys.executable, "-c", PROBE], cwd=BACKEND, env=env, capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stderr[-3000:]
    assert "securo sign-in" in done.stdout


def test_luxforge_mode_without_its_database_refuses_to_start():
    env = {**os.environ, "AUTH_MODE": "luxforge", "LUXFORGE_AUTH_DATABASE_URL": ""}
    done = subprocess.run([sys.executable, "-c", "import app.main"], cwd=BACKEND, env=env, capture_output=True, text=True, timeout=300)
    assert done.returncode != 0
    assert "LUXFORGE_AUTH_DATABASE_URL" in done.stderr
