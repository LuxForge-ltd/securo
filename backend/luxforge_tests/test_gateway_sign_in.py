"""Securo with AUTH_MODE=luxforge: the caller is the Foundry account Gateway acts for.

Every request here is what Gateway's forwarder sends: its service token as the bearer and the
person it acts for in X-LuxForge-On-Behalf-Of. All people and addresses are synthetic.
"""
from __future__ import annotations

import uuid

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from luxforge_tests.conftest import REALM_URL
from luxforge_tests.realm import SyntheticRealm

pytestmark = pytest.mark.asyncio(loop_scope="session")


@pytest.fixture(scope="session")
def realm() -> SyntheticRealm:
    return SyntheticRealm(REALM_URL)


@pytest.fixture(scope="session")
def tokens(realm):
    return realm.tokens()


@pytest_asyncio.fixture(loop_scope="session")
async def client():
    from app.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://securo-backend") as http:
        yield http


@pytest.fixture(autouse=True)
def no_account_cache(monkeypatch):
    monkeypatch.setattr("app.luxforge.identity.ACCOUNT_CACHE_SECONDS", 0.0)


def acting(token: str, account_id: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-LuxForge-On-Behalf-Of": account_id}


def address() -> str:
    return f"person-{uuid.uuid4().hex[:8]}@example.com"


async def _session():
    from app.core.database import async_session_maker

    return async_session_maker()


async def links_for(account_id: str) -> int:
    from app.luxforge.models import AccountLink

    async with await _session() as session:
        return await session.scalar(select(func.count()).select_from(AccountLink).where(AccountLink.account_id == account_id))


async def test_nobody_named_is_unauthorised(client, tokens):
    assert (await client.get("/api/users/me")).status_code == 401
    # Gateway's token alone, acting for nobody, is not a person.
    answer = await client.get("/api/users/me", headers={"Authorization": f"Bearer {tokens.gateway}"})
    assert answer.status_code == 401


async def test_first_use_makes_a_user_with_a_personal_workspace(client, realm, tokens):
    email = address()
    account = realm.account(email)
    me = await client.get("/api/users/me", headers=acting(tokens.gateway, account))
    assert me.status_code == 200, me.text
    body = me.json()
    assert body["email"] == email
    assert body["is_superuser"] is False
    assert body["is_verified"] is True
    assert await links_for(account) == 1

    workspaces = await client.get("/api/workspaces", headers=acting(tokens.gateway, account))
    assert workspaces.status_code == 200, workspaces.text
    assert len(workspaces.json()) == 1

    again = await client.get("/api/users/me", headers=acting(tokens.gateway, account))
    assert again.json()["id"] == body["id"]
    assert await links_for(account) == 1


async def test_two_new_people_never_see_each_other(client, realm, tokens):
    one, two = realm.account(address()), realm.account(address())
    first = (await client.get("/api/workspaces", headers=acting(tokens.gateway, one))).json()
    second = (await client.get("/api/workspaces", headers=acting(tokens.gateway, two))).json()
    assert {w["id"] for w in first}.isdisjoint({w["id"] for w in second})
    # Nor can one pick the other's workspace by header.
    peek = await client.get("/api/accounts", headers={**acting(tokens.gateway, one), "X-Workspace-Id": second[0]["id"]})
    assert peek.status_code in (403, 404)


async def test_realm_role_decides_who_administers_securo(client, realm, tokens):
    account = realm.account(address(), role="owner")
    me = await client.get("/api/users/me", headers=acting(tokens.gateway, account))
    assert me.json()["is_superuser"] is True
    assert (await client.get("/api/admin/users", headers=acting(tokens.gateway, account))).status_code == 200

    realm.set_role(account, "member")
    me = await client.get("/api/users/me", headers=acting(tokens.gateway, account))
    assert me.json()["is_superuser"] is False
    assert (await client.get("/api/admin/users", headers=acting(tokens.gateway, account))).status_code == 403


async def test_a_closed_or_unknown_account_is_refused(client, realm, tokens):
    account = realm.account(address())
    assert (await client.get("/api/users/me", headers=acting(tokens.gateway, account))).status_code == 200
    realm.close(account)
    assert (await client.get("/api/users/me", headers=acting(tokens.gateway, account))).status_code == 401
    assert (await client.get("/api/users/me", headers=acting(tokens.gateway, str(uuid.uuid4())))).status_code == 401


async def test_only_gateway_acting_for_someone_is_accepted(client, realm, tokens):
    account = realm.account(address())
    # A service without identity:act-for may not name a person.
    assert (await client.get("/api/users/me", headers=acting(tokens.no_act_for, account))).status_code == 401
    # A person's own token sent straight here skips Gateway, so it is refused too.
    own = realm.person_token(account)
    assert (await client.get("/api/users/me", headers=acting(own, account))).status_code == 401
    # A made-up token.
    assert (await client.get("/api/users/me", headers=acting("lf_x.y", account))).status_code == 401


async def test_an_existing_securo_address_is_never_joined_by_email(client, realm, tokens):
    from app.models.user import User

    email = address()
    async with await _session() as session:
        session.add(User(email=email, hashed_password="not-a-real-hash", is_active=True))
        await session.commit()
    account = realm.account(email)
    answer = await client.get("/api/users/me", headers=acting(tokens.gateway, account))
    assert answer.status_code == 409
    assert await links_for(account) == 0


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/api/auth/login"),
        ("POST", "/api/auth/register"),
        ("POST", "/api/auth/forgot-password"),
        ("POST", "/api/auth/reset-password"),
        ("GET", "/api/auth/oidc/config"),
        ("POST", "/api/auth/passkeys/authenticate/options"),
        ("GET", "/api/setup/status"),
        ("POST", "/api/setup/create-admin"),
    ],
)
async def test_securo_credential_routes_are_not_mounted(client, method, path):
    answer = await client.request(method, path, json={})
    assert answer.status_code in (404, 405), f"{method} {path} answered {answer.status_code}"


async def test_address_and_password_belong_to_the_realm(client, realm, tokens):
    account = realm.account(address())
    headers = acting(tokens.gateway, account)
    assert (await client.get("/api/users/me", headers=headers)).status_code == 200
    email = await client.patch("/api/users/me", headers=headers, json={"email": address()})
    assert email.status_code == 403
    password = await client.patch("/api/users/me", headers=headers, json={"password": "another-password-123"})
    assert password.status_code == 403
    # Preferences are still Securo's.
    language = await client.patch("/api/users/me", headers=headers, json={"preferences": {"language": "en"}})
    assert language.status_code == 200, language.text


async def test_the_api_schema_names_gateway_as_the_way_in(client):
    from app.main import app

    schemes = app.openapi()["components"]["securitySchemes"]
    assert schemes["LuxForgeGateway"] == {"type": "apiKey", "in": "header", "name": "X-LuxForge-On-Behalf-Of"}
