# Deployment: public replay and protected live operator

Countersign ships as two separate surfaces. Only the first is ever public.

| | Public read-only replay | Live operator app |
|---|---|---|
| What | `dashboard/public/index.html` (one static file) + `dashboard/public/_headers` | `python -m countersign.app` |
| Built by | `uv run python scripts/build_judge_app.py` (offline, from committed runs) | — |
| Data | Recorded results of the live Meko Cloud runs and the SEC scenario, recomputed from raw files | Live Meko datapack, Claude/NIM models |
| Network | None. A CSP pinned to the inline script's SHA-256 sets `connect-src 'none'`, `default-src 'none'`, `form-action 'none'` | Meko Cloud and model APIs, server side only |
| Credentials | None in the page (build drops Meko datapack/conversation ids; scanned for keys, emails and paths) | Environment only: `ANTHROPIC_API_KEY`, `NVIDIA_API_KEY`, `MEKO_API_KEY`, `COUNTERSIGN_OPERATOR_TOKEN`, `COUNTERSIGN_APPROVERS` |
| Approvals | Practice decisions in the browser, labelled; never sent anywhere | Authenticated approver name + token (≥ 16 chars, constant-time compare), audited; unknown approvers refused and logged |
| Who can reach it | Anyone with the link | Binds to `127.0.0.1` only; refuses foreign `Host` and `Origin` headers (DNS rebinding, CSRF) |

## Publish the public replay

Any static host works; nothing runs server side. Publish **only** the `dashboard/public/` folder, never the
repository root (which contains raw runs and the live app).

```bash
uv run python scripts/build_judge_app.py      # writes dashboard/public/index.html
uv run pytest -q tests/test_judge_app.py      # asserts the public CSP and that live code paths are off
```

- **Netlify / Cloudflare Pages:** publish directory `dashboard/public`, no build command (the built file
  is committed). `_headers` adds `frame-ancestors 'none'`, `X-Frame-Options: DENY`, `nosniff` and a strict referrer
  policy.
- **GitHub Pages:** serve `dashboard/public/`. It ignores `_headers`; the meta CSP still blocks every network request,
  but framing protection is lost (acceptable for a read-only replay).

Status on 26 December 2026: **not published.** The page was tested from a sub-address, as GitHub Pages serves it: no sign-in, one request, no error. Making the replay public is an outward-facing step for the owner
to take or explicitly request.

## Run the live operator (protected)

```bash
set -a; source .env; set +a                                    # keys stay in the environment
export COUNTERSIGN_OPERATOR_TOKEN="$(python3 -c 'import secrets;print(secrets.token_hex(24))')"
export COUNTERSIGN_APPROVERS="risk-lead:$(python3 -c 'import secrets;print(secrets.token_hex(24))')"
MEKO_TARGET=cloud uv run python -m countersign.app            # http://127.0.0.1:8765
```

Do not expose this port publicly. For remote reviewers, put it behind an authenticating proxy (SSO, VPN or an
identity-aware tunnel) that forwards the `Host` header as `127.0.0.1:<port>`, or demo it from the operator's machine.
The live app runs the evaluated pipeline (`EVALUATED_PIPELINE`): every in-scope note is checked by Claude Sonnet **and** by
an NVIDIA-hosted Nemotron model. Consequences:

- Note text leaves for a second provider. The NVIDIA endpoint is a trial for prototyping, so use synthetic data only.
- Without `NVIDIA_API_KEY` the hunt stops as FAILED before anything is deleted or changed.
- That endpoint is limited to about 40 requests a minute, so about 200 notes take 5 minutes or more. Stages may run
  up to 40 minutes, and the server answers one request at a time while a stage runs.

The live app spends the operator's own Meko credits and Claude budget (`scripts/judges.py` pauses at $10, stops at $15).

## Report an incident in the console

The console's *Report an incident* page needs to know which agents and memory it may touch. Copy `workspace.example.json`, fill in your datapack, agents
and scope, and name the file when you start the server:

```bash
COUNTERSIGN_WORKSPACE=workspace.json MEKO_TARGET=cloud uv run python -m countersign.app
```

Starting and resuming need the operator token; decisions need an approver's name and token. One investigation runs at a time, in the background. If the server
stops, start it again and press **Resume**. To try all this without keys: `uv run python scripts/demo_server.py`.

| Route | Does |
|---|---|
| `GET /api/workspace` | What is in scope, for the form |
| `POST /api/investigations` | Checks the report, opens the incident and starts it (operator) |
| `POST /api/incidents/<id>/resume` | Goes on at the first unfinished stage (operator) |
| `POST /api/incidents/<id>/decisions` | One decision for each item, all checked before any is stored; then it continues (approver) |
| `GET /api/incidents/<id>/report` | The recovery report as Markdown |

## Keep the ledger in YugabyteDB or PostgreSQL

SQLite is the default and needs no setup. A database server adds what a file cannot: row locks between several operators, and
triggers that reject any update or delete of the audit chain and of past memory versions (a database owner could still drop them).

```bash
docker compose up -d --wait yugabyte
```

```bash
COUNTERSIGN_DATABASE_URL=postgresql://yugabyte@127.0.0.1:5433/yugabyte MEKO_TARGET=cloud uv run python -m countersign.app
```

PostgreSQL 16 works the same way: `docker compose --profile postgres up -d --wait postgres`, then
`postgresql://countersign:countersign@127.0.0.1:5434/countersign`. The containers listen on localhost only and have demo
passwords, so do not expose them. Check either one with:

```bash
docker compose --profile postgres up -d --wait && uv run pytest tests/test_ledger.py -q
```

Tests that need a server are skipped when none is running.

For a database in the cloud, see [the ledger in YugabyteDB AMP](amp-ledger.md).

`GET /api/incidents/<id>/evidence` answers "what did the agent know when it decided?": for each memory a decision read, the
ledger's text for that moment, the text the agent's trace claims, whether they match, what the memory says now, and the
correction that replaced it.

## Pre-publish checklist

- [ ] `uv run pytest -q` passes
- [ ] `uv run python scripts/reconcile_v3.py` reports that all invariants hold
- [ ] `uv run python scripts/validate_claims.py` reports every claim valid
- [ ] `dashboard/public/index.html` rebuilt from the frozen commit; `git status` clean
- [ ] `grep -E "sk-|nvapi-|gsk_|Bearer |@[a-z0-9-]+\.[a-z]|/Users/" dashboard/public/index.html` finds nothing
- [ ] Open the page with devtools: no network requests after load, no console errors
- [ ] Repository licence chosen before the repository itself is made public (owner decision; see README)

## Closing an incident

- `CLOSED`: nothing is open. `CLOSED_PARTIAL`: every stage ran, but the operator page still lists open work.
- Only decisions made through the approval API with an approver token count as a person's. Script decisions are `simulated`.
- Add `claim.aliases` to the incident spec, for example `["lobby kiosk"]`, so that kept notes describing the entity in other
  words are listed for a person. Matching needs every word of the alias.
- Never put the entity's identifier in the incident id: the app refuses to start such an incident.
