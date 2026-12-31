"""Securo's Gateway extension (LuxForge fork, docs/luxforge/adr/0010).

Securo's Gateway signs people in on the application's own Foundry realm and is the only API the
browser reaches. Securo's backend stays a private service, run with ``AUTH_MODE=luxforge``: this
extension passes each of Securo's API paths on to it with Gateway's service token and the caller
named (Foundry's ``forward_router``), and the backend decides what the person may do.

Configuration, on the Gateway service:

- ``SECURO_API_URL``: Securo's backend on the private network (``http://backend.internal:8000``).
- ``SECURO_API_TOKEN`` or ``SECURO_API_TOKEN_FILE``: Gateway's service token for Securo
  (``lf_...``), a realm service holding ``securo:use`` and ``identity:act-for``.

Without ``SECURO_API_URL`` the extension adds its permission and roles but no paths.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from gateway import APIExtension, GatewayContext

USE = "securo:use"
USE_LABEL = "Use Securo"

# Securo's own API, by the first part of its path (`/api/<part>`), as Securo's backend serves it
# with AUTH_MODE=luxforge. Its sign-in, setup and password routes are not served there, and
# `/api/admin` is listed by sub-path because Gateway owns `/api/admin/v1`.
PREFIXES = (
    "access-log",
    "access-tokens",
    "accounts",
    "agents",
    "asset-groups",
    "assets",
    "backups",
    "budgets",
    "categories",
    "category-groups",
    "collections",
    "connections",
    "currencies",
    "dashboard",
    "document-ai",
    "export",
    "fiscal",
    "forecast",
    "fx-rates",
    "goals",
    "groups",
    "household",
    "import-logs",
    "info",
    "invoice-schedules",
    "invoices",
    "mortgage-payments",
    "notifications",
    "payees",
    "plugins",
    "products",
    "reconciliation",
    "recurring-transactions",
    "reports",
    "rules",
    "search",
    "settings",
    "timezones",
    "transactions",
    "ui",
    "users",
    "workspaces",
)
ADMIN_PREFIXES = (
    "access-log",
    "accounting-mode",
    "date-format",
    "default-colors",
    "email",
    "instance-mode",
    "number-format",
    "provider-settings",
    "registration-status",
    "settings",
    "timezone",
    "users",
)
# Uploads and the assistant's replies are streamed instead of read whole.
STREAM_PATHS = ("*/chat", "import*", "*/attachments*", "*/import*", "restore*", "*/restore*")
MAX_BODY = 16 * 1024 * 1024  # Securo takes attachments up to 10 MB, plus the form around them
WORKSPACE_HEADER = "X-Workspace-Id"


class SecuroGatewayError(RuntimeError):
    """The extension's configuration is incomplete, in words for the start-up report."""


def _token(env: Mapping[str, str]) -> Any:
    value = env.get("SECURO_API_TOKEN", "").strip()
    path = env.get("SECURO_API_TOKEN_FILE", "").strip()
    if value and path:
        raise SecuroGatewayError("Set SECURO_API_TOKEN or SECURO_API_TOKEN_FILE, not both")
    if value:
        return value
    if not path:
        raise SecuroGatewayError("SECURO_API_URL is set but no token is: set SECURO_API_TOKEN or SECURO_API_TOKEN_FILE")

    def read() -> str:
        # Read on each call, so a reissued token is picked up without a restart.
        return Path(path).read_text(encoding="utf-8").strip()

    return read


def endpoints(context: GatewayContext) -> list[Any]:
    from foundry.api.forward import forward_router

    env = context.config.env or os.environ
    upstream = env.get("SECURO_API_URL", "").strip().rstrip("/")
    if not upstream:
        return []
    token = _token(env)
    api = context.config.api_prefix
    routers = []
    paths = [f"/{part}" for part in PREFIXES] + [f"/admin/{part}" for part in ADMIN_PREFIXES]
    for path in paths:
        routers.append(
            forward_router(
                context.endpoints,
                prefix=f"{api}{path}",
                upstream=upstream,  # the whole path is passed on: Gateway's and Securo's are the same
                token=token,
                permission=USE,
                summary="Securo, acting for the caller",
                tags=("securo",),
                max_body=MAX_BODY,
                stream_paths=STREAM_PATHS,
                forward_headers=(WORKSPACE_HEADER,),
            )
        )
    return routers


extension = APIExtension(
    name="securo",
    permissions={USE: USE_LABEL},
    roles={"owner": (USE,), "admin": (USE,), "member": (USE,)},
    endpoints=endpoints,
)
