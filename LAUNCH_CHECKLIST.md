# Coach pilot launch gates

This checklist separates code-level evidence from live verification. A source
push, passing tests, or healthy web process does not certify a usable film pipeline
or accurate basketball statistics. Review remains optional for coaches.

## Latest local verification

- Backend discovery: 568 tests passed with network access denied and dotenv
  loading disabled, including processing-retry and fallback recovery checks and nine
  deployment-workflow checks using fake HTTP commands.
- The combined ML/worker regression suite passes 852 tests with network access
  denied. This does not measure basketball accuracy on additional games.
- Frontend actual-source harnesses: library loading 8, link-import retries 15,
  clip playback 16, unknown points 30, legacy possession values 70, email
  verification 12, auth submission 17, film workspace failure isolation 71,
  team actions 16, team loading 6 checks passed.
- The actual multipart transport module passes 22 synthetic recovery tests.
  `cd aim-app && npm run test:reliability` runs these and the other frontend
  harnesses without real API calls or file transfers. The December 22 follow-up
  adds processing retry/reconciliation checks and 16 game-list/create regression
  groups, including list retries, independent errors, newer drafts and ID upserts.
- Explicit analysis recovery now uses the existing review rerun endpoint to
  restart absent/failed detection or redraft events from completed tracks, with
  configuration, source/intake, membership and unresolved-worker guards. The
  review UI reconciles successful or ambiguous POST responses with GET, never
  automatically repeats POST, and ignores abandoned responses. Its new
  actual-source regression fails against the previous lost-response behavior.
- A composed offline API smoke passes account verification/login, team/invite/
  roster setup, game association, multipart replay/completion, actual processing
  service result ingestion, proxy signing and segment-to-clip publication. It
  checks member/outsider/cross-team reads. Email, storage and worker transports
  remain synthetic; see `backend/docs/coach-prototype-smoke.md`.
- Full-game evaluation passes 25 focused tests, including prediction-withheld
  preparation and a frozen-hash-checked prediction join. These are synthetic
  correctness tests, not independent basketball labels or accuracy measurements.
- Application TypeScript and targeted dashboard/API lint passed.
- Offline preflight verified the local migration graph through `0018` and the
  worker entrypoint structure for the selected direct-upload-only configuration.
  It did not load private environment files. The invoking shell lacks required
  database/signing configuration, so its overall preflight did not pass. This
  says nothing about the actual production environment.
- The latest production frontend webpack build passed with network access
  denied, including compilation, TypeScript, all nine static pages and trace
  collection. Telemetry, Sentry DSNs and source-map upload credentials were
  disabled; the public API base was a synthetic loopback URL. This verifies
  the local build, not production environment values or a deployment.
- Incremental PostgreSQL SQL for `0015 -> 0018` generated successfully with
  synthetic settings and network access denied. No database was connected or
  changed; this does not establish the live starting revision or migration safety.

Reproduce the latest frontend build with installed dependencies:

```sh
cd aim-app
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env NEXT_TELEMETRY_DISABLED=1 SENTRY_AUTH_TOKEN= SENTRY_DSN= \
  NEXT_PUBLIC_SENTRY_DSN= NEXT_PUBLIC_BASE_URL=http://127.0.0.1:8000 \
  npm run build -- --webpack
```

## Current live blocker

The December 22 prototype work adds a safe read-only release probe; it does not
supersede the dated observation below. Use
`backend/tools/release_probe.py --base-url HTTPS_ORIGIN --expected-commit EXPECTED_SHA --json`
with the intended deployed backend commit, not necessarily the local HEAD.
The probe checks only liveness/commit and film-database readiness; a pass does
not verify storage, worker access, full-game processing, or statistical accuracy.
See `backend/docs/release-preflight.md` for invocation and limitations.

For independent game validation, `ml/tools/full_game_eval.py prepare-review`
can prepare an unreviewed prediction-withheld annotation packet. `join-review`
checks the frozen reviewed hash and original prediction-input provenance before
joining predictions. Neither supplies human labels nor establishes reviewer
independence or model accuracy. See `ml/docs/full_game_eval.md` before preparing
or joining evaluation evidence.

A December 22 follow-up using bounded unauthenticated requests received no HTTP
response from either public endpoint before timeout. The new release probe did
not pass. This does not establish the deployed commit or current database state,
and does not distinguish a deployment delay, service outage or network-path issue.
The dated HTTP 503 evidence below must not be treated as a new diagnosis.

A single public read-only probe at approximately `2026-12-14T01:06Z`
(December 13 in Los Angeles) observed `/health` HTTP 200, status `ok`, backend
commit `098c484`; `/ready` returned HTTP 503, scope `film_database`, check
`unavailable_or_incompatible`. This is a failed launch gate, not proof that a
specific migration is missing. Connectivity, schema compatibility or cleanup
can produce the same safe response. No private film rows, credentials or
source URLs were requested, and no migration or deployment was performed.

Diagnose the intended production database and its permissions/schema through
the authorized release procedure before changing live state. Do not disable
the readiness check, assume the shell's database is production, or blindly
apply migrations to explain away this result. The probe is point-in-time
evidence; recheck after the diagnosed problem has been addressed.

A separate, explicitly read-only check of the locally configured database
observed migration marker `0015`. Catalog-only queries also found the import
columns (`game_upload.import_job_id`, `import_started_at`), all five replay-table
columns and `shot_event.point_value_source` absent from its visible schema.
The sessions verified read-only transaction mode, used statement/lock timeouts,
then rolled back and closed. No application film data was selected or modified.
This database has not independently been identified as the running backend's
production target. The evidence is consistent with the failed readiness gate,
but does not by itself prove that deployment's exact failure cause.

The next operational action is to confirm the intended target and authorize its
reviewed migration rollout through `0018`, not to keep changing statistical
thresholds or bypass readiness. Migration SQL was only generated offline; it
has not been executed against either the configured or production database.

## Required before inviting pilot coaches

1. **Compatible release:** verify migrations through `0018` in the actual target
   database through the reviewed migration procedure. Drain incompatible old
   writers. Serve compatible readers before publishing version-5 worker events.
   Confirm the deployed frontend, backend, and Modal worker versions together.
2. **Backend readiness:** confirm the expected commit on `/health` and the scoped
   `film_database` compatibility response on `/ready`. The deploy workflow now
   requires both. This does not prove the entire pipeline is available.
3. **Storage and worker access:** verify R2 credentials, CORS, signed playback,
   incomplete-multipart lifecycle, Modal secrets/functions, codecs, disk capacity,
   and timeouts. Frontend/backend credentials do not establish worker access.
4. **One full authorized game:** as an ordinary coach, sign in, choose the correct
   team, upload film, leave/reopen the page, observe processing, play the result,
   and inspect stats/coverage. Check time alignment at the beginning and end.
   Do not reuse development metrics as a pass criterion for model accuracy.
5. **Failure recovery:** interrupt a direct upload and resume it; retry after an
   ambiguous import response when link import is enabled. Confirm no duplicate
   library row for the same acknowledged request. Check failed processing has
   actionable feedback and that a failure in clips does not hide available film.
6. **Authorization and corrections:** verify a non-member cannot access the
   film, clips or stats; verify intended member/coach permissions. Optionally
   correct a shot and confirm cross-view totals update without silently turning
   unresolved field goals into two points. No review-completion gate is required.
7. **Operational ownership:** choose a small pilot cohort, identify who handles
   failed jobs/storage cleanup, and establish support and rollback procedures.
   Record outcomes without signed URLs, credentials or private video in Git.

## Optional link intake gate

Direct upload is a valid pilot scope. Enable link import only after its separate
configuration and authorized-provider checks pass. A private Hudl team account
or ordinary watch link is not, by itself, a supported downloadable source.
Verify the actual supported direct-download path without the coach first
downloading the large file to a laptop. Do not advertise universal Hudl sync.

## Separate gate for automatic-stat accuracy claims

Obtain additional independently reviewed games and measure shot detection,
make/miss, 2/3-point availability, team/player identity, and supported possession
events on a declared evaluation cohort. Include missed attempts, not only known
detected shots. Existing cached/development agreement and synthetic correctness
tests are not independent generalization evidence. Keep assists/steals hidden
and retain explicit unknown/partial coverage until supported.

See `backend/docs/release-preflight.md`, `backend/docs/point-value-availability.md`,
`backend/docs/film-import.md`, and `aim-app/LINK_IMPORT_RELIABILITY.md` for contracts
and operational limitations. No live verification or deployment is performed by
this document.
