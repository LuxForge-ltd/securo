# L0010. Sign-in through the application's Gateway (sign-in hooks 1 to 7)

- Status: Accepted (LuxForge fork)
- Date: 2026-12-31
- Builds on: [L0001](0001-household-module.md)

## Context

Securo signs people in itself (fastapi-users: password, passkey, TOTP, optional OIDC). A person
who has never used it sees a login card with no way to create an account and no way to recover a
password unless the instance has mail set up and registration switched on.

LuxForge applications keep their own accounts, but sign-in and account management go through the
application's Gateway, on Foundry's identity, with the Foundations screens (sign in, create
account, forgot and reset password). Foundations calls Foundry's identity API, so putting those
screens in front of Securo's own accounts would mean rebuilding Foundry's identity inside
Securo. Instead, Securo gets its own Gateway realm and trusts the Gateway in front of it.

## Decision

- **One switch.** `AUTH_MODE` is `securo` (default, exactly upstream) or `luxforge`. With
  `securo`, nothing under `app.luxforge` is imported and Foundry need not be installed.
- **Who is calling.** In `luxforge` mode the only authentication backend reads Gateway's
  act-for request: Gateway's service token plus `X-LuxForge-On-Behalf-Of`. Foundry's
  `api_authoriser` checks the token against the realm database
  (`LUXFORGE_AUTH_DATABASE_URL`), which must hold `identity:act-for` and `securo:use`. Anything
  else, including a person's own API token, gets 401.
- **Accounts to users.** `lf_account_links` maps a realm account id to one Securo user. On first
  use Securo creates the user through its own `UserManager.create`, so the usual sign-up work
  runs (Personal workspace, wallet, categories, rules). The user's password is random and never
  used. An existing Securo user with the same email is never linked automatically: the request
  answers 409 until the account move (a later phase) links it on purpose.
- **Roles.** Realm roles `owner` and `admin` make the user a Securo superuser; `member` does not.
  The role and the account's open or closed state are read on each request, cached for 30
  seconds. A closed or disabled account gets 401.
- **Securo's own sign-in is off.** Its credential routes (login, register, setup, passkeys, TOTP,
  OIDC, password reset, email change) are not mounted, `local_auth_enabled()` is false, and
  changing the email through `PATCH /api/users/me` answers 403: the email belongs to the realm.
- **Own migration chain.** `lf_account_links` lives in a LuxForge chain (`lf_alembic_version`),
  run after the household chain by `python -m app.household.migrate`, only in `luxforge` mode.
- **Web app.** With `VITE_AUTH_MODE=luxforge` at build time, Foundations' `AuthGate` stands in front of
  Securo: brand row, Log in, Create an account, forgotten password and the emailed-link landings.
  Securo renders only once the Gateway has a session; its own login, registration, setup, password
  and OIDC pages are replaced, and the account menu's password, two-step and passkey entries become
  one "Sign-in and security" entry that opens Foundations Settings at `/account/settings`. Calls carry
  the Gateway's cookie and `X-LuxForge-Request`, never a bearer token. The Foundations code sits
  outside `src/` (`frontend/luxforge/`) and is aliased in only with the switch, so Securo's own
  type-check, tests and build never need `@luxforge/framework`.
- **Image.** Foundry is installed into the backend image only when the `LUXFORGE_SPEC` build
  argument is set, pinned to a Foundry commit, with the GitHub token as a build secret that is
  not left in the image.

## Consequences

- Upstream code changes are small, marked hooks (sign-in hooks 1 to 16, see `LUXFORGE.md`).
- Passwords cannot carry over (Securo's hashes are not Foundry's scrypt), so moved people set a
  password once through Foundations' reset.
- Securo's `X-Workspace-Id` header has to reach the backend, and Securo serves lists at the bare
  prefix (`/api/workspaces`). Foundry's `forward_router` gained both (`forward_headers`, and the bare
  prefix) at Securo's request.
- Shared invoice links (`/api/public/*`, no sign-in) and callers with an API token are not passed
  on yet: `forward_router` always names a signed-in caller, and Securo's backend accepts only a
  person. Both stay with Securo's own instance until the platform offers them.
- Later phases: the Gateway extension and its dev environment, and the account move proven on a
  restored copy. The live switch is a separate decision.
