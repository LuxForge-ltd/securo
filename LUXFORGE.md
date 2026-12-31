# Securo at LuxForge

This repository is LuxForge's fork of [Securo](https://github.com/securo-finance/securo), the
open-source, self-hosted personal finance manager by the Securo authors. LuxForge runs it for a
household and plans to add an isolated Household module. It stays a close, upstream-compatible
fork: Securo's own code is changed as little as possible, and LuxForge additions live in their
own module.

The documentation in `README.md`, `CONTRIBUTING.md`, `AGENTS.md` and `docs/` applies unless this
file says otherwise.

## Licence

Securo's licence and copyright notices apply unchanged (see `LICENSE`).

## Branches

| Branch | Holds |
| --- | --- |
| `main` | The fork's copy of upstream `main`, under the operator's control. |
| `upstream-main` | Tracks upstream `securo-finance/securo` `main`. Only fast-forwarded from upstream; never committed to. |
| `Dev` | The LuxForge integration and deployment branch. It starts at the upstream release tag LuxForge runs (`v0.23.0`) and takes upstream releases by pull request. |
| `phase-XX-*` | One approved change each, merged into `Dev` by pull request. |

Upstream releases reach `Dev` by merging an upstream release tag, never upstream `main` directly,
so `Dev` always sits on a released upstream version plus LuxForge changes.

## Versions

LuxForge's version of this fork is in `VERSION` (SemVer, starting at `0.0.1`; each phase adds one
to PATCH). It is separate from Securo's own release number, which stays in the upstream files.

## Working rules

- LuxForge agent and contributor rules: Pillars
  [`standards/ai-agent-governance.md`](https://github.com/LuxForge-ltd/pillars/blob/main/standards/ai-agent-governance.md).
  The integration branch is `Dev`; the phase ledger is `PHASES.md`.
- Securo's own rules in `AGENTS.md` still apply to any code change (workspace boundary, write
  gates, exact money, numbered migrations, translations, tests).
- No GitHub Actions run for LuxForge work. Builds, tests and checks run on LuxForge devices
  (Pillars `standards/devices.md`). Upstream's workflow files are left in place so upstream
  merges stay clean.
- Dev and test deployments go to LuxRail (Pillars `standards/luxrail.md`), as the `securo`
  project, LAN only, with synthetic data.
- Credentials and infrastructure values stay out of the repository.

## The household module

LuxForge's household planning lives in its own package and is off unless switched on
(decision record: [`docs/luxforge/adr/0001-household-module.md`](docs/luxforge/adr/0001-household-module.md)).

| Where | What |
| --- | --- |
| `backend/app/household/` | Models, services, API (`/api/household`), schedule, pot-ledger and contribution-engine and interest rules (pure), the month planner, debts, migrate wrapper, row-security grants |
| `ops/backup/` | The Securo nightly backup: dump, pull, prune and restore test, as installed on the hosts |
| `frontend/src/household/` | The month, money, settings and commitments pages, household nav and route guard, API client, English strings, tests, and a development-only page for the browser check (`e2e/`) |
| `frontend/scripts/household-browser-check.mjs` | The scripted browser check at 390 pixels (L0007) |
| `backend/household_migrations/`, `backend/household_alembic.ini` | The household migration chain (`hh_alembic_version`; `hh_0001` foundations, `hh_0002` periods and commitments, `hh_0003`–`hh_0004` income, pots and the pot ledger, `hh_0005` method policy per month, `hh_0006` the planner, `hh_0007` debts and interest) |
| `backend/household_tests/` | Household tests, outside Securo's `tests/` |
| `backend/scripts/check_household_migration_chain.py` | The chain checker |
| `backend/scripts/household_restore_drill.py` | The restore drill: compares a database with its restored backup (L0008) |
| `docs/luxforge/household-access-review.md` | The access review of every household route |
| `docs/luxforge/adr/` | LuxForge decision records (L0001 onwards) |

Switches: `HOUSEHOLD_ENABLED` (instance, default `false`), then the workspace's own household
setting (owner or manager, default off).

Upstream files touched, each marked `LuxForge fork, household hook N`. Check these first when
merging an upstream release:

| Hook | File | Edit |
| --- | --- | --- |
| 1 | `backend/app/main.py` | Mount the household router and middleware when enabled |
| 2 | `backend/app/services/module_service.py` | `ModuleId.HOUSEHOLD`, its catalog entry and `HouseholdModuleProvider` |
| 3 | `backend/app/core/config.py` | `household_enabled` setting |
| 4 | `backend/app/worker.py` | The household jobs (month opening, nightly integrity check), scheduled only when enabled |
| 5 | `backend/app/services/backup_service.py` | Household data in the in-app workspace backup (`household.json`), cleared before and restored after Securo's rows, only when enabled (L0009) |
| 7 | `docker-compose.yml` | Migrate job and start-up check run `python -m app.household.migrate` |
| 9 | `frontend/src/components/app-layout.tsx` | Sidebar slot for the household links (shown only when the module is on) |
| 10 | `frontend/src/App.tsx` | Household routes (`/household`, `/household/commitments`, `/household/money`, `/household/settings`); `/recurring` redirects to Commitments when the module is on |

Hooks 8 and 16 from the plan are not used: the household module id, nav link and English strings
live in `frontend/src/household/` so Securo's pinned frontend tests stay unchanged (see L0002).

Commands, from `backend/`:

```sh
python -m app.household.migrate upgrade       # Securo's chain, then the household chain (if enabled)
python -m app.household.migrate check-heads   # start-up check for both chains
python -m app.household.cli apply-row-security <role>   # after app.cli apply-row-security, when ROW_SECURITY_ENABLED
python scripts/check_household_migration_chain.py
python scripts/household_restore_drill.py SOURCE_URL RESTORED_URL   # after pg_restore into a fresh database
HOUSEHOLD_TEST_URL=postgresql+asyncpg://... uv run pytest household_tests -p no:cacheprovider
```

The browser check, from `frontend/` with the Vite dev server running on port 5199 and the
`playwright` package installed:

```sh
BASE_URL=http://127.0.0.1:5199 node scripts/household-browser-check.mjs household-390.png
```

On LuxRail (Dreadnaught, project `securo`, environment `dev`, LAN only, synthetic data), since
2026-12-05:

- `backend`, `celery-beat` and `frontend` build from this repository, branch `Dev` (root directories
  `backend` and `frontend`), and deploy on every merge to `Dev`.
- `HOUSEHOLD_ENABLED=true` on `backend` and `celery-beat`.
- The backend pre-deploy command is `python -m app.household.migrate upgrade`. The start commands
  check both chains with `python -m app.household.migrate check-heads`, and keep the Wave 1
  workarounds (the worker inside `backend`, the probe listener in `celery-beat`).
- The household module is on for the synthetic workspace `Household A+B` only.
- To turn it off without losing data, set `HOUSEHOLD_ENABLED=false`. Going back to the upstream
  images is a rollback to the previous deployments: the household only added tables.

## Sign-in through the application's Gateway (L0010)

With `AUTH_MODE=luxforge`, people sign in through Securo's own LuxForge Gateway realm, on Foundry
accounts and the Foundations screens, instead of Securo's own login. Default `securo` is exactly
upstream: nothing below is imported and Foundry need not be installed.

| Path | What it holds |
| --- | --- |
| `backend/app/luxforge/` | The Gateway caller backend (`identity.py`), the `securo:use` permission and roles (`permissions.py`), the account link model (`models.py`) |
| `backend/luxforge_migrations/`, `backend/luxforge_alembic.ini` | The sign-in chain (`lf_alembic_version`; `lf_0001` account links, needs Securo at `135`) |
| `backend/luxforge_tests/` | Sign-in tests on PostgreSQL with a synthetic realm, outside Securo's `tests/` |
| `frontend/src/luxforge/` | The build switch and Gateway sign-out (`mode.ts`), the stand-in for the Foundations screens when off (`sign-in.tsx`), the replaced sign-in routes and the "could not open your account" page (`routes.tsx`), the account menu entry (`menu.tsx`) |
| `frontend/luxforge/` | The Foundations sign-in gate and Settings page (`sign-in.tsx`, built in only with the switch), their styles, a type-check config, and the browser check of the whole journey through a local Gateway |
| `luxforge/securo-gateway/` | Securo's Gateway extension (`securo-gateway`, entry point `securo`): passes Securo's API paths on to the private backend for the signed-in caller; its README has the configuration and tests |

Switches: `AUTH_MODE` (`securo` or `luxforge`, default `securo`); with `luxforge`,
`LUXFORGE_AUTH_DATABASE_URL` (the realm database Gateway uses, separate from Securo's) is required
and Securo's own login, registration, setup, passkeys, TOTP, OIDC, password reset and email change
are not mounted. The backend image installs Foundry only when built with `LUXFORGE_SPEC`, a pip
spec pinned to a Foundry commit (`luxforge[postgres,identity] @ git+https://github.com/LuxForge-ltd/foundry@<commit>`),
with the `GITHUB_TOKEN` build secret. The frontend's switch is `VITE_AUTH_MODE=luxforge` at build time, with
`LUXFORGE_FOUNDRY_REF` (a Foundry commit) to build `@luxforge/framework` from; the image is then served
behind Securo's Gateway (`BACKEND_URL` is the Gateway, which answers `/api/` and `/foundry/`).

Upstream files touched, each marked `LuxForge fork, sign-in hook N`:

| Hook | File | Edit |
| --- | --- | --- |
| 1 | `backend/app/core/config.py` | `auth_mode` and `luxforge_auth_database_url` settings |
| 2 | `backend/app/core/auth.py` | The Gateway backend replaces the JWT backend when `AUTH_MODE=luxforge` (imported only then) |
| 3 | `backend/app/household/migrate.py` | Runs and checks the sign-in chain after the household chain, only when `AUTH_MODE=luxforge` |
| 4 | `backend/app/core/auth_policy.py` | `local_auth_enabled()` is false when `AUTH_MODE=luxforge` |
| 5 | `backend/app/core/auth.py` | `UserManager.update` refuses an email change (403 `EMAIL_MANAGED_BY_SIGN_IN`) |
| 6 | `backend/app/main.py` | Securo's credential and setup routers are not mounted when `AUTH_MODE=luxforge` |
| 7 | `backend/Dockerfile` | Optional `LUXFORGE_SPEC` build argument installs Foundry with the token as a build secret |
| 8 | `frontend/vite.config.ts` | With `VITE_AUTH_MODE=luxforge`: `@/luxforge/sign-in` is the Foundations version, `/foundry/` is never the offline fallback, and the dev server proxies it |
| 9 | `frontend/src/main.tsx` | The app is wrapped in `SignInGate` (a plain wrapper when off) |
| 10 | `frontend/src/lib/api.ts`, `frontend/src/lib/agents-stream.ts` | Behind the Gateway: no bearer token, `X-LuxForge-Request` on every call, and a 401 does not jump to `/login` |
| 11 | `frontend/src/contexts/auth-provider.tsx` | Behind the Gateway the session is the cookie; a 409 (older account not moved yet) ends it like a 401; sign-out ends the Gateway session |
| 12 | `frontend/src/App.tsx` | Securo's login, setup, registration, password and OIDC pages are replaced; `/account/settings` is Foundations Settings |
| 13 | `frontend/src/components/app-layout.tsx`, `frontend/src/components/workspace-switcher.tsx` | The password, two-step and passkey entries become one "Sign-in and security" entry |
| 14 | `frontend/src/hooks/use-local-auth.ts` | Securo's own credential controls are off behind the Gateway |
| 15 | `frontend/Dockerfile` | Optional `VITE_AUTH_MODE` and `LUXFORGE_FOUNDRY_REF` build `@luxforge/framework` in, without touching the lock |
| 16 | `frontend/default.conf.template` | `/foundry/` is proxied to `BACKEND_URL` like `/api/` |

Commands, from `backend/`:

```sh
AUTH_MODE=luxforge python -m app.household.migrate upgrade   # Securo's chain, household (if enabled), then sign-in
LUXFORGE_TEST_URL=postgresql://... uv run pytest luxforge_tests -p no:cacheprovider   # needs Foundry installed
```

From `frontend/`, with `@luxforge/framework` installed (`npm install --no-save <its packed .tgz>`):

```sh
npx tsc -p luxforge                                   # type-check the Foundations sign-in
VITE_AUTH_MODE=luxforge npx vite build                # the web app behind the Gateway
REALM_DB_URL=... SECURO_DB_URL=... node luxforge/sign-in-browser-check.cjs   # local Gateway only
```

Securo internals the household calls directly (check at every upstream merge):
`category_line_service.rescale_template_lines`, `fx_rate_service.stamp_primary_amount` and
`recurring_transaction_service._first_occurrence_on_or_after` (write-through to recurring rows, L0002).
