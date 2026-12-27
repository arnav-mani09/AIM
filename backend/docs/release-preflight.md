# Offline film release preflight

## Runtime film-database readiness

`GET /health` remains a database-independent liveness and deployed-commit check.
`GET /ready` separately verifies that the configured database can resolve every
mapped `game_upload`, `film_upload_request`, `shot_event`, `team_creation_request`,
`game_creation_request`, `film_segment_request`, `manual_event_request` and
`possession` column
using one zero-row SELECT with explicit outer joins. This includes the revision
`0018` point-value provenance column, recovery tables through revision `0022`,
and explicit possession team ownership in revision `0023`.
Missing columns, missing tables, connectivity failures and transaction-cleanup
failures produce a safe,
uncached HTTP 503 without exposing SQL, endpoints, source links or credentials.
The check rolls back and does not read film rows, run migrations or invoke workers.

The repository's Render Blueprint targets `/ready` for its health check. Existing
services need that Blueprint setting synced or an equivalent operator setting;
pushing this source does not prove the provider applied the configuration.
Apply prerequisite migrations through the normal release procedure before
expecting the new version to become healthy. No migration is auto-applied here.

The response scope is explicitly `film_database`: HTTP 200 is not proof of
complete schema/index/permission compatibility, R2 access, worker deployment,
link-import readiness or statistical accuracy. Keep the broader preflight and
operator checks below.

## Standalone deployed release probe (explicit network opt-in)

The GitHub deployment hook sends one HTTPS POST with a five-second connection
timeout and 30-second total curl timeout. Only a 2xx response reports a requested
deployment; redirects, transport failures and other statuses fail without an
automatic retry or raw provider output. A timed-out POST may already have reached
Render: inspect provider state before manually retrying. The shell tests use a
fake curl executable and do not establish actual delivery or provider behavior.

From the repository root, with an operator-selected HTTPS origin and expected Git SHA:

```bash
python3 backend/tools/release_probe.py --base-url https://your-service.example --expected-commit abcdef0 --json
```

This complements, rather than replaces or re-runs, the existing deployment
workflow gate and offline `film_import_preflight.py`. It sends exactly one
unauthenticated GET each to `/health` and `/ready`, with no retries, proxy use,
redirect following, credentials, application imports or configuration loading.
It accepts only an HTTPS origin without userinfo, path, query or fragment.
TLS certificate verification uses Python's standard defaults.
Each request has a five-second socket timeout, a 16 KiB response cap and an
isolated worker terminated after a ten-second wait (including DNS and slow
responses); process startup/cleanup adds small overhead. No mutations, migrations,
film downloads, worker invocations or database connections are performed by the tool.

`/health` must return HTTP 200, `status=ok`, and the expected seven-character
commit. Supply either seven lowercase hex characters or the full 40-character
SHA; only its first seven characters can be checked against the server contract.
`/ready` must return HTTP 200 and exactly
`{"status":"ready","scope":"film_database","checks":{"film_database":"compatible"}}`.
Output contains only fixed check names/statuses, never URLs, bodies or exception
details. Exit codes: 0 both checks verified, 1 failed/unavailable, 2 invalid input.
A passing probe is not release certification or proof of worker/storage/import
access, statistical accuracy or a live end-to-end film flow. The two requests are
not an atomic deployment snapshot. No live service is contacted by its offline tests:

```bash
cd backend && .venv/bin/python -m unittest tests.test_release_probe
```

## Offline prerequisites

The backend deployment workflow also checks the expected `/health` commit and
the explicit `/ready` film-database contract before reporting success. HTTP 200
alone, a wrong readiness scope, or a current commit with an incompatible database
does not pass. Requests have bounded connection/total timeouts; the workflow
retries at most 40 times. This is still not worker, storage, import, or statistical
accuracy certification. It does not apply migrations or repair failed readiness.

`tests.test_backend_deploy_workflow` executes the actual workflow shell with fake
HTTP tools, no network, and two synthetic attempts. Seven of nine checks fail
against the previous liveness-only workflow; all nine pass after the readiness
gate, including response errors, malformed JSON, stale commits and wrong scopes.

This is a prerequisite checker, **not a deployment or release certification**.
It supports both enabled authorized direct-download imports and the existing
direct-upload-only rollout. It changes no application configuration, database
schema, deployment, bucket, or worker. Run it against a checkout containing the
backend and worker sources.

## Run

From the repository root:

```bash
backend/.venv/bin/python backend/tools/film_import_preflight.py
backend/.venv/bin/python backend/tools/film_import_preflight.py --json
```

The script is also executable and works from any working directory. Offline
checks use only the Python standard library. No dependency installation is
needed. It reads **only the process environment**, local Python source, and
migration files. It never loads `.env`, `.env.local`, Modal profiles, application
settings, database models, or migration execution code. Supply the target
backend environment through your existing secure environment mechanism, not
command-line secret values. Do not assume your current shell matches production.

Local Settings defaults are extracted without executing application code:
`FILM_IMPORT_ENABLED=false`, empty allowlist, `MODAL_FILM_APP=aim-film`,
`R2_BUCKET=aim-film`, and `DETECTION_ENABLED=false` in the current checkout.
Explicit environment values override these defaults. Presence is required for
`DATABASE_URL`, `SECRET_KEY`, R2 account/access/secret keys, bucket and Modal app.
Presence does not validate secret strength, credentials, placeholder values,
database URL syntax, or remote resources.

The allowlist accepts comma-separated exact ASCII fully-qualified DNS hostnames
(case-insensitive, whitespace around entries allowed). URLs, IP literals, ports,
wildcards, trailing dots and empty entries are rejected. This is deliberately
stricter than the runtime's string splitting. No DNS lookup occurs; valid syntax
does **not** establish public addresses, ownership, authorized downloads, or
safe redirect chains. Include all authorized redirect hosts and keep it narrow.

Both Modal environment tokens must be supplied together. On Render they are
required by this check. Elsewhere, an absent pair is `not_checked`: an existing
local Modal profile might work, but the tool never reads it. A token pair is only
`configured`, never proof of deployed worker access.

## What results mean

- `configured`: a process environment/default prerequisite is present or has
  valid syntax; no remote verification or secret-value validation occurred.
- `verified`: a specifically named local structural check passed, or the
  explicitly requested database revision query matched. Not a wider guarantee.
- `not_checked`: no evidence was obtained. Follow the check's actionable message.
- `invalid`: a missing or malformed prerequisite, broken local contract, or
  mismatched database revision blocks the selected scope.

Local checks inspect the Settings declaration, migration graph (one complete
head, including revision `0016` and its import columns plus revision `0017` and
its durable upload replay columns, revision `0018` shot value provenance,
recovery ledgers through `0022` and `0023` possession ownership), decorated worker
entrypoints, worker app/config alignment, import environment contract and local
downloader availability. Detection requires `detect_players` and `make_events`
in addition to `make_proxy`. Enabled imports also require `import_film`.
These checks do not execute or comprehensively validate worker behavior.

JSON includes `scope`, `local_prerequisites_passed`, `import_enabled`,
`database_check_requested`, `checks`, and `exit_code`. `release_ready` is always
`false`. Disabled imports select `scope: direct_upload_only`; passing local
checks does not claim import readiness or an all-feature release pass. An empty
allowlist is permitted in this scope, but a supplied malformed list is flagged.
Database/import migration availability is checked even with imports disabled:
the shared upload model and keyed intake depend on those columns/tables.
Revisions through `0023` must be applied through the normal release process before the
new backend serves traffic. Drain old writers during rollout; they do not
preserve tombstones on deletion. The checker does not apply migrations or
prove the live database has the declared keys, constraints or permissions.

The unknown-point contract also requires a coordinated backend, frontend and
version-5 event worker release. Apply the additive nullable column first, serve
compatible readers before publishing `fg_unknown`, and do not allow older
readers to consume new event kinds. See [point-value-availability.md](point-value-availability.md)
for compatibility and rollback restrictions. This checker performs no deployment
or migration. Backend pushes to `main` can trigger the repository's Render
deployment workflow; that workflow does not apply schema migrations, and a push
does not establish a successful deployment or live acceptance.

Exit codes are deterministic:

| Code | Meaning |
| --- | --- |
| 0 | Selected-scope **local prerequisites only** passed; remote unchecked items remain. If requested, the database head also matched. |
| 1 | At least one blocking prerequisite or revision mismatch. Takes priority over code 3. |
| 2 | Invalid CLI invocation. Arguments are not echoed, including unknown arguments. |
| 3 | Local checks passed, but an explicitly requested database check could not be verified. |

Neither output format prints configuration values, allowlist contents, source
URLs, database endpoints, exception details, or credentials. The tool accepts no
source URL argument and performs no film downloads, paid calls, Modal/R2 API
calls, migration application, or deployment.

## Optional configured-database revision check

**This flag allows a network connection. Do not use it for offline validation.**

```bash
backend/.venv/bin/python backend/tools/film_import_preflight.py --check-database --json
```

Only with this explicit flag does the tool import the already-installed
`psycopg` driver and connect to the process `DATABASE_URL`. Supported schemes are
`postgresql`, `postgres`, and `postgresql+psycopg`, with an explicit hostname and
database. URL query options and fragments are deliberately unsupported so they
cannot override connection safety options; such configurations are reported
`not_checked`, without connecting. Do not strip required TLS options just to
make this check pass; use an independently reviewed read-only release check if
your connection policy requires unsupported URL options.

Connection timeout is five seconds. Connection startup requests read-only
transactions, a five-second statement timeout, and a two-second lock timeout.
Because a connection pooler may not preserve startup transaction mode, the tool
also executes `SET TRANSACTION READ ONLY` and reapplies both timeouts with
transaction-local settings before its first query, then confirms the actual
transaction's read-only status. It refuses to query the revision if
either step fails. It then issues `SELECT version_num FROM alembic_version`.
It rolls back and closes, never
commits. Missing driver, unsupported URL, denied SELECT, missing version table,
or connection/query failure remains `not_checked`; errors are value-free.
An empty, behind, unknown or multiple revision set is a blocking mismatch.
No Alembic environment or migration function is executed.

This verifies only the configured database's revision marker against local
source. It does **not** identify the database as production, inspect physical
columns/schema drift, or prove application permissions/search-path correctness.
Use least-privilege credentials and your normal release procedure independently.

## Still required outside this tool

Follow [film-import.md](film-import.md) for operator setup and security limits.
Independently verify the deployed Modal app, required CPU/GPU functions, runtime
credentials and `aim-r2` secret (including `R2_BUCKET`), ffmpeg/ffprobe packaging,
temporary disk capacity, worker timeouts and no-retry import behavior. Backend
R2 values do not prove the separate Modal secret is provisioned. Verify R2
playback/CORS and lifecycle abortion of incomplete multipart uploads; reconcile
orphaned completed objects. Apply schema updates through the normal reviewed
release process, never this tool.

No result certifies live Hudl compatibility. Ordinary Hudl watch/share/login
pages, HLS/DASH, interactive authentication, cookies and DRM are unsupported.
Only authorized direct MP4/MOV downloads meeting the import contract qualify;
direct upload remains the fallback. Any live compatibility validation must be
separately authorized and avoid leaking signed source URLs.

## Focused offline tests

```bash
cd backend
.venv/bin/python -m unittest tests.test_film_import_preflight -v
```

Tests use explicit synthetic environments, block sockets/DNS and private config
reads, and mock the optional database driver. They do not read real `.env`
files, contact a live database, install dependencies, deploy, or download media.
