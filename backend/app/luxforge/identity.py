"""Who is calling, when Securo's Gateway signs people in (LuxForge fork, sign-in hook 2).

With ``AUTH_MODE=luxforge`` Securo issues no sessions of its own. People sign in, register and
recover their password through the application's Gateway (Foundry identity, Foundations screens),
and Gateway passes each request on to this backend with its own service token and the person it
acts for (``X-LuxForge-On-Behalf-Of``, or ``X-LuxForge-On-Behalf-Of-Token`` for someone using an
API token). This module is the one fastapi-users authentication backend in that mode:

- Foundry's ``api_authoriser`` checks the service token and the act-for against the realm's
  database (``LUXFORGE_AUTH_DATABASE_URL``), and that both hold ``securo:use``. Securo never reads
  a password, a session cookie or a second factor.
- The account is matched to its Securo user through ``lf_account_links``. An account that has
  never used Securo gets a new user, exactly as Securo's own registration made one (Personal
  workspace, wallet, default categories and rules). An address that already belongs to a Securo
  user who is not linked is refused, never joined: those people are linked by the account move.
- The realm decides who administers Securo: owners and administrators of the realm are Securo
  superusers, everyone else is not, checked on every request.

Every route that already depends on ``current_active_user``, ``current_superuser`` or a
fastapi-users dependency gets its user from here, unchanged.
"""

from __future__ import annotations

import logging
import secrets
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Optional, cast

from fastapi import HTTPException, Request, status
from fastapi.openapi.models import APIKey, APIKeyIn
from fastapi.security.base import SecurityBase
from fastapi_users import BaseUserManager, exceptions
from fastapi_users.authentication import AuthenticationBackend
from fastapi_users.authentication.strategy.base import StrategyDestroyNotSupportedError
from fastapi_users.authentication.transport.base import TransportLogoutNotSupportedError
from sqlalchemy.exc import IntegrityError

from app.luxforge import permissions
from app.luxforge.models import AccountLink
from app.models.user import User

logger = logging.getLogger(__name__)

ON_BEHALF_OF = "X-LuxForge-On-Behalf-Of"
ON_BEHALF_OF_TOKEN = "X-LuxForge-On-Behalf-Of-Token"
#: How long an account's role and address are reused before the realm is asked again.
ACCOUNT_CACHE_SECONDS = 30.0


class LuxForgeConfigError(RuntimeError):
    """``AUTH_MODE=luxforge`` without what it needs, in words for the start-up log."""


@dataclass(frozen=True)
class RealmAccount:
    id: str
    email: str
    display_name: str
    role: str


@dataclass
class Realm:
    """The sign-in realm's database, as Foundry reads it."""

    get_db: Callable[..., Any]
    authorise: Callable[[Any, str], Any]
    registry: Any
    _accounts: dict[str, tuple[float, Optional[RealmAccount]]] = field(default_factory=dict)

    async def caller(self, request: Request) -> Optional[str]:
        """The account Gateway acts for, or None when the request names nobody Securo accepts."""

        from foundry.api.errors import ApiError

        if not (request.headers.get(ON_BEHALF_OF) or request.headers.get(ON_BEHALF_OF_TOKEN)):
            return None
        try:
            principal = await self.authorise(request, permissions.USE)
        except ApiError as refusal:
            logger.info("Gateway request refused: %s", refusal.code)  # Foundry logs the details
            return None
        # Only Gateway, acting for someone, is accepted: a person's own token sent straight here
        # would skip Gateway's endpoint registry.
        if principal.kind != "service" or not principal.on_behalf_of:
            return None
        return str(principal.on_behalf_of)

    async def account(self, account_id: str) -> Optional[RealmAccount]:
        cached = self._accounts.get(account_id)
        if cached is not None and time.monotonic() - cached[0] < ACCOUNT_CACHE_SECONDS:
            return cached[1]
        from fastapi.concurrency import run_in_threadpool
        from foundry.identity.authority import Authority
        from foundry.identity.gate import _with_db

        def read(db: Any) -> Optional[RealmAccount]:
            found = Authority(db, self.registry).account(account_id)
            if found is None or found.closed or found.disabled:
                return None
            return RealmAccount(found.id, found.email, found.display_name, found.role)

        account = await run_in_threadpool(_with_db, self.get_db, read)
        self._accounts[account_id] = (time.monotonic(), account)
        return account


def realm_from_settings(settings: Any) -> Realm:
    """The realm named by ``LUXFORGE_AUTH_DATABASE_URL``; raises ``LuxForgeConfigError``."""

    url = settings.luxforge_auth_database_url.get_secret_value().strip()
    if not url:
        raise LuxForgeConfigError(
            "AUTH_MODE=luxforge needs LUXFORGE_AUTH_DATABASE_URL: the sign-in realm's PostgreSQL "
            "database (Gateway's AUTH_DATABASE_URL)"
        )
    try:
        from foundry.accounts import PermissionRegistry
        from foundry.identity.authority import ACT_FOR, api_authoriser
        from foundry.identity.hosting import identity_hosting_from_environment
    except ImportError as error:  # the image was built without LUXFORGE_SPEC
        raise LuxForgeConfigError(
            f"AUTH_MODE=luxforge needs the luxforge package (Foundry), which is not installed: {error}"
        ) from error
    try:
        hosting = identity_hosting_from_environment({"AUTH_DATABASE_URL": url}, application_name="securo")
    except Exception as error:  # AuthConfigError names each problem
        raise LuxForgeConfigError(f"LUXFORGE_AUTH_DATABASE_URL is not usable: {error}") from error
    registry = PermissionRegistry(
        {permissions.USE: permissions.LABEL, ACT_FOR: "Act on behalf of an account (services only)"},
        role_defaults={role: list(granted) for role, granted in permissions.ROLES.items()},
    )
    return Realm(get_db=hosting.get_db, authorise=api_authoriser(hosting.get_db, registry), registry=registry)


async def user_for_account(
    account: RealmAccount, user_manager: BaseUserManager, request: Optional[Request]
) -> User:
    """The Securo user linked to ``account``, made the first time the account uses Securo."""

    session = cast(Any, user_manager.user_db).session  # the SQLAlchemy adapter (get_user_db)
    user = await _linked_user(session, account.id)
    if user is None:
        user = await _first_use(session, account, user_manager, request)
    admin = account.role in permissions.ADMIN_ROLES
    if user.is_superuser != admin or not user.is_active:
        user.is_superuser = admin
        user.is_active = True
        session.add(user)
        await session.commit()
        await session.refresh(user)
    return user


async def _linked_user(session: Any, account_id: str) -> Optional[User]:
    link = await session.get(AccountLink, account_id)
    if link is None:
        return None
    return await session.get(User, link.user_id)


async def _first_use(session: Any, account: RealmAccount, user_manager: BaseUserManager,
                     request: Optional[Request]) -> User:
    from app.schemas.user import UserCreate
    from app.services import account_lookup_service

    if await account_lookup_service.find_account_by_email(session, account.email) is not None:
        logger.warning("Sign-in refused: account %s has the address of a Securo user not yet moved", account.id)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Securo already has a user with this email address, and it is not linked to this "
                "account yet. Ask Securo's administrator to move it."
            ),
        )
    # No usable password: this user only ever signs in through Gateway. Securo's registration
    # hook (Personal workspace, wallet, categories, rules) runs because a request is given.
    try:
        user = await user_manager.create(
            UserCreate(email=account.email, password=secrets.token_urlsafe(48)),
            safe=True,
            request=request,
        )
    except exceptions.UserAlreadyExists:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Try again in a moment.") from None
    user.is_verified = True  # the realm proved the address before the account existed
    session.add(user)
    session.add(AccountLink(account_id=account.id, user_id=user.id, origin="first_use"))
    try:
        await session.commit()
    except IntegrityError:  # another first request linked it at the same moment
        await session.rollback()
        linked = await _linked_user(session, account.id)
        if linked is None:
            raise
        return linked
    await session.refresh(user)
    logger.info("Securo user %s made for account %s on first use", user.id, account.id)
    return user


class _GatewayCaller(SecurityBase):
    """The transport's scheme: hands the request itself to the strategy, which reads Gateway's
    headers. Documented as the act-for header so the OpenAPI schema says how callers are named."""

    def __init__(self) -> None:
        self.model = APIKey(**{"in": APIKeyIn.header}, name=ON_BEHALF_OF)
        self.scheme_name = "LuxForgeGateway"

    async def __call__(self, request: Request) -> Request:
        return request


class GatewayTransport:
    scheme = _GatewayCaller()

    async def get_login_response(self, token: str):  # Gateway signs people in
        raise TransportLogoutNotSupportedError()

    async def get_logout_response(self):
        raise TransportLogoutNotSupportedError()

    @staticmethod
    def get_openapi_login_responses_success() -> dict:
        return {}

    @staticmethod
    def get_openapi_logout_responses_success() -> dict:
        return {}


class GatewayStrategy:
    def __init__(self, realm: Realm):
        self.realm = realm

    async def read_token(self, token: Any, user_manager: BaseUserManager) -> Optional[User]:
        if not isinstance(token, Request):
            return None
        account_id = await self.realm.caller(token)
        if account_id is None:
            return None
        account = await self.realm.account(account_id)
        if account is None:
            return None
        return await user_for_account(account, user_manager, token)

    async def write_token(self, user: User) -> str:
        raise StrategyDestroyNotSupportedError()

    async def destroy_token(self, token: str, user: User) -> None:
        raise StrategyDestroyNotSupportedError()


def gateway_backend(realm: Realm) -> AuthenticationBackend:
    return AuthenticationBackend(
        name="luxforge-gateway",
        transport=cast(Any, GatewayTransport()),  # fastapi-users' Transport protocol, by shape
        get_strategy=lambda: cast(Any, GatewayStrategy(realm)),
    )


__all__ = [
    "ON_BEHALF_OF",
    "ON_BEHALF_OF_TOKEN",
    "LuxForgeConfigError",
    "Realm",
    "RealmAccount",
    "gateway_backend",
    "realm_from_settings",
    "user_for_account",
]
