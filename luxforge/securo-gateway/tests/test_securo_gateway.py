"""Securo's Gateway extension: its configuration, the paths it claims, and a forwarded call from a
signed-in caller to a stand-in Securo backend, with Gateway's service token and the caller named.

The forwarding test needs PostgreSQL: set SECURO_GATEWAY_TEST_DATABASE_URL (an admin URL; each test
makes and drops its own database)."""

from __future__ import annotations

import os
import socket
import threading
import time
import uuid
from collections.abc import Iterator
from typing import Any
from urllib.parse import urlparse

import pytest
from fastapi import FastAPI, Request
from gateway.app import RESERVED_PREFIXES, ROLES
from gateway.extension import check_extensions, installed_extensions

import securo_gateway
from securo_gateway import SecuroGatewayError, extension


def test_the_extension_is_found_by_its_entry_point_and_is_valid() -> None:
    assert [found.name for found in installed_extensions(["securo"])] == ["securo"]
    assert check_extensions([extension], api_prefix="/api", roles=ROLES, reserved=RESERVED_PREFIXES) == []


def test_every_role_may_use_securo() -> None:
    assert extension.permissions == {"securo:use": "Use Securo"}
    assert all(extension.roles[role] == ("securo:use",) for role in ROLES)


def test_the_token_comes_from_one_place_only(tmp_path) -> None:
    with pytest.raises(SecuroGatewayError, match="no token"):
        securo_gateway._token({})
    with pytest.raises(SecuroGatewayError, match="not both"):
        securo_gateway._token({"SECURO_API_TOKEN": "lf_a.b", "SECURO_API_TOKEN_FILE": str(tmp_path / "t")})
    assert securo_gateway._token({"SECURO_API_TOKEN": " lf_a.b \n"}) == "lf_a.b"
    file = tmp_path / "token"
    file.write_text("lf_first.secret\n", encoding="utf-8")
    read = securo_gateway._token({"SECURO_API_TOKEN_FILE": str(file)})
    assert read() == "lf_first.secret"
    file.write_text("lf_second.secret", encoding="utf-8")
    assert read() == "lf_second.secret"  # a reissued token is picked up without a restart


def test_gateway_keeps_its_own_admin_paths() -> None:
    paths = [f"/{part}" for part in securo_gateway.PREFIXES] + [f"/admin/{part}" for part in securo_gateway.ADMIN_PREFIXES]
    assert "/admin" not in paths
    first_parts = {path.split("/")[1] for path in paths} | {path.split("/")[2] for path in paths if path.startswith("/admin/")}
    assert not first_parts & {"v1", "account", "identity", "meta", "ws", "tower"}


# --- forwarding, end to end --------------------------------------------------------------------


@pytest.fixture()
def database_url() -> Iterator[str]:
    psycopg2 = pytest.importorskip("psycopg2")
    raw = os.getenv("SECURO_GATEWAY_TEST_DATABASE_URL")
    if not raw:
        pytest.skip("SECURO_GATEWAY_TEST_DATABASE_URL is not configured")
    parsed = urlparse(raw)
    name = f"securo_gateway_test_{uuid.uuid4().hex}"
    admin = {
        "dbname": parsed.path.lstrip("/") or "postgres",
        "user": parsed.username or "postgres",
        "password": parsed.password or "",
        "host": parsed.hostname or "localhost",
        "port": parsed.port or 5432,
    }
    connection = psycopg2.connect(**admin)
    connection.autocommit = True
    with connection.cursor() as cursor:
        cursor.execute(f'CREATE DATABASE "{name}"')
    try:
        yield raw.rsplit("/", 1)[0] + f"/{name}"
    finally:
        with connection.cursor() as cursor:
            cursor.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        connection.close()


@pytest.fixture()
def securo_backend() -> Iterator[tuple[str, list[dict[str, Any]]]]:
    """A stand-in for Securo's backend that records what reaches it."""
    uvicorn = pytest.importorskip("uvicorn")
    seen: list[dict[str, Any]] = []
    app = FastAPI()

    @app.api_route("/api/{path:path}", methods=["GET", "POST"])
    async def anything(path: str, request: Request) -> dict[str, Any]:
        seen.append({"path": request.url.path, "query": request.url.query, "headers": dict(request.headers)})
        return {"path": path}

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.02)
    try:
        yield f"http://127.0.0.1:{port}", seen
    finally:
        server.should_exit = True
        thread.join(5)


def _service_token(url: str, registry: Any) -> str:
    from foundry.identity import Authority
    from foundry.identity.authority import ACT_FOR
    from foundry.identity.hosting import identity_hosting_from_environment
    from foundry.postgres import Queries
    from gateway.provision import _with_service_only

    manager = identity_hosting_from_environment({"AUTH_DATABASE_URL": url}, application_name="test").open_manager()
    try:
        authority = Authority(Queries(manager), _with_service_only(registry))
        service = authority.create_service("securo-api", "Gateway, calling Securo", ["securo:use", ACT_FOR], owner=None, by=None)
        secret, _ = authority.issue_token("Gateway to Securo", ["securo:use", ACT_FOR], service=service, by=None)
        manager.commit()
        return secret
    finally:
        manager.close()


def _member(url: str, registry: Any) -> tuple[str, str, str]:
    """A member account with an API token and a signed-in session; returns (token, session, id)."""
    from datetime import UTC, datetime, timedelta

    from foundry.accounts import AccountStore, new_token, token_hash
    from foundry.identity import Authority
    from foundry.identity.hosting import identity_hosting_from_environment
    from foundry.postgres import Queries

    manager = identity_hosting_from_environment({"AUTH_DATABASE_URL": url}, application_name="test").open_manager()
    try:
        queries = Queries(manager)
        account = AccountStore(queries, roles=ROLES).create(
            email="member@example.com", display_name="member", role="member", password="a long enough password"
        )
        token, _ = Authority(queries, registry).issue_token(
            "live", sorted(registry.defaults("member")), account=account, by=account.id
        )
        now = datetime.now(UTC)
        session = new_token()
        manager.execute_required(
            "INSERT INTO sessions (token_hash, user_id, created_at, expires_at, last_seen_at) VALUES (%s, %s, %s, %s, %s)",
            values=(token_hash(session), str(account.id), now, now + timedelta(hours=1), now),
        )
        manager.commit()
        return token, session, str(account.id)
    finally:
        manager.close()


REQUEST = {"X-LuxForge-Request": "1"}


def test_a_signed_in_caller_reaches_securo_as_themselves(database_url: str, securo_backend, tmp_path) -> None:
    from fastapi.testclient import TestClient
    from gateway.app import create_gateway
    from gateway.config import gateway_config_from_environment

    upstream, seen = securo_backend
    token_file = tmp_path / "securo-token"
    token_file.write_text("not yet issued", encoding="utf-8")
    env = {
        "GATEWAY_APP_NAME": "securo",
        "GATEWAY_SITE_NAME": "Securo",
        "GATEWAY_ENVIRONMENT": "dev",
        "AUTH_DATABASE_URL": database_url,
        "AUTH_BASE_URL": "https://securo.example.com",
        "AUTH_SECRET": "s" * 40,
        "AUTH_METHODS": "password,email_code",
        "AUTH_OWNER_EMAIL": "owner@example.com",
        "SECURO_API_URL": upstream + "/",
        "SECURO_API_TOKEN_FILE": str(token_file),
    }
    built = create_gateway(gateway_config_from_environment(env), env=env, extensions=[extension])
    with TestClient(built.app, base_url="https://securo.example.com") as client:
        token_file.write_text(_service_token(database_url, built.permissions), encoding="utf-8")
        token, session, member_id = _member(database_url, built.permissions)

        assert client.get("/api/accounts/1", headers=REQUEST).status_code == 401  # nobody signed in: nothing forwarded
        assert seen == []

        client.cookies.set("lf_securo_session", session)
        answer = client.get("/api/accounts/1?page=2", headers={**REQUEST, "X-Workspace-Id": "ws-7"})
        assert answer.status_code == 200, answer.text
        assert answer.json() == {"path": "accounts/1"}
        assert client.get("/api/admin/users/9", headers=REQUEST).status_code == 200
        bare = client.get("/api/workspaces", headers=REQUEST, follow_redirects=False)
        assert bare.status_code == 200 and bare.json() == {"path": "workspaces"}  # no slash redirect
        client.cookies.clear()
        # An API-token caller is named by the token's id, which Securo's backend does not accept yet.
        assert client.get("/api/accounts/2", headers={"Authorization": f"Bearer {token}"}).status_code == 200

    first = seen[0]
    assert first["path"] == "/api/accounts/1" and first["query"] == "page=2"
    assert first["headers"]["x-workspace-id"] == "ws-7"
    assert first["headers"]["x-luxforge-on-behalf-of"] == member_id
    assert first["headers"]["authorization"].startswith("Bearer lf_")  # Gateway's own service token
    assert "cookie" not in first["headers"]  # the caller's session never leaves Gateway
    assert seen[1]["path"] == "/api/admin/users/9"
    assert seen[2]["path"] == "/api/workspaces"
    third = seen[3]["headers"]
    assert third["authorization"] != f"Bearer {token}"
    assert "x-luxforge-on-behalf-of" not in third and third["x-luxforge-on-behalf-of-token"]
