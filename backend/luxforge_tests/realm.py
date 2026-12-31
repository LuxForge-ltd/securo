"""A synthetic sign-in realm, set up the way Gateway sets up its own (Foundry identity)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from foundry.accounts import AccountStore
from foundry.identity.authority import ACT_FOR, Authority
from foundry.identity.hosting import identity_hosting_from_environment, prepare_authority_database, prepare_identity_database
from foundry.postgres import Queries

from app.luxforge import permissions
from app.luxforge.identity import realm_from_settings

ROLES = ("owner", "admin", "member")


@dataclass
class Tokens:
    gateway: str  # the service Gateway passes requests on with (act-for + securo:use)
    no_act_for: str  # a service holding securo:use but not identity:act-for


class SyntheticRealm:
    def __init__(self, url: str):
        self.hosting = identity_hosting_from_environment({"AUTH_DATABASE_URL": url})
        manager = self.hosting.open_manager()
        try:
            prepare_identity_database(manager)
            prepare_authority_database(manager)
            manager.commit()
        finally:
            manager.close()
        from app.core.config import get_settings

        self.registry = realm_from_settings(get_settings()).registry

    def run(self, work) -> Any:
        manager = self.hosting.open_manager()
        try:
            result = work(Queries(manager))
            manager.commit()
            return result
        finally:
            manager.close()

    def account(self, email: str, role: str = "member", name: str = "Person") -> str:
        return self.run(lambda db: AccountStore(db, roles=ROLES).create(
            email=email, display_name=name, role=role, password="synthetic-password-1234").id)

    def set_role(self, account_id: str, role: str) -> None:
        self.run(lambda db: db.execute("UPDATE users SET role = %s WHERE id = %s", (role, account_id)))

    def close(self, account_id: str) -> None:
        self.run(lambda db: AccountStore(db, roles=ROLES).close(account_id))

    def person_token(self, account_id: str) -> str:
        def issue(db):
            authority = Authority(db, self.registry)
            return authority.issue_token("person", [permissions.USE], account=authority.account(account_id), by=None)[0]
        return self.run(issue)

    def tokens(self) -> Tokens:
        def issue(db):
            authority = Authority(db, self.registry)
            gateway = authority.create_service("securo-api", "Gateway, calling Securo", [permissions.USE, ACT_FOR], owner=None, by=None)
            plain = authority.create_service("securo-plain", "Securo without act-for", [permissions.USE], owner=None, by=None)
            return Tokens(
                gateway=authority.issue_token("gateway", [permissions.USE, ACT_FOR], service=gateway, by=None)[0],
                no_act_for=authority.issue_token("plain", [permissions.USE], service=plain, by=None)[0],
            )
        return self.run(issue)
