# securo-gateway

Securo's Gateway extension (LuxForge fork, see `docs/luxforge/adr/0010-sign-in-through-gateway.md`).

Securo's Gateway signs people in on Securo's own Foundry realm and is the only API the browser
reaches. Securo's backend runs as a private service with `AUTH_MODE=luxforge`. This extension
passes each of Securo's API paths (`/api/accounts`, `/api/workspaces`, `/api/admin/users` and the
rest) on to that backend with Gateway's service token, naming the signed-in person in
`X-LuxForge-On-Behalf-Of`. `X-Workspace-Id` is passed through; cookies and the caller's own
credentials never leave Gateway. The backend decides what the person may do.

## Configuration, on the Gateway service

| Variable | Meaning |
| --- | --- |
| `GATEWAY_EXTENSIONS` | `securo` |
| `SECURO_API_URL` | Securo's backend on the private network, for example `http://backend.internal:8000` |
| `SECURO_API_TOKEN` or `SECURO_API_TOKEN_FILE` | Gateway's service token for Securo: a realm service holding `securo:use` and `identity:act-for`. The file is read on each call, so a reissued token needs no restart. |

Without `SECURO_API_URL` the extension adds its permission (`securo:use`, held by every role) and
no paths.

## Gateway's service token for Securo

Run once in the Gateway container (Gateway 0.0.41 or later, with `GATEWAY_EXTENSIONS` including
`securo`), then point `SECURO_API_TOKEN_FILE` at the file:

```bash
gateway service-token securo-api --permission securo:use --permission identity:act-for --to-file /data/secrets/securo-api.token --label "Securo API"
```

A later run keeps the working token. The token is written readable only by its owner and is never
printed.

## Install and check

```bash
pip install luxforge-gateway ./luxforge/securo-gateway
gateway config check
gateway routes | grep securo
```

## Tests

```bash
pip install pytest uvicorn
SECURO_GATEWAY_TEST_DATABASE_URL=postgresql://postgres@localhost:5432/postgres pytest luxforge/securo-gateway
```

The forwarding test makes and drops its own database, runs a stand-in Securo backend, and checks
that a signed-in caller reaches it as themselves through Gateway.

## Not forwarded yet

- Shared invoice links (`/api/public/...`): Foundry's forwarder needs a named caller.
- API-token callers are named by token id (`X-LuxForge-On-Behalf-Of-Token`), which Securo's
  backend refuses for now.
