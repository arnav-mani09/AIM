# AIM progress report — December 28, 2026

## Verified local work

The first user-authorized bounded L4 training smoke completed using an
isolated copy of existing labels: two epochs, batch four, 900-second function
timeout, fixed CPU/RAM limits, no function retries or GPU fallback. Two tiny
negative box-coordinate roundoff values are normalized only in the copy and
logged; original annotations remain unchanged. Both epochs, validation and
artifact download completed; safe weights loading confirms four classes and
input size 960. Detector COCO AP is 0.611514 on 44 reused development images,
not box-score accuracy or evidence of improvement over v4. Billing remains
unverified; no production promotion occurred.
65 focused tests and all 919 ML/worker tests pass offline. See
`ml/docs/budget_training_smoke_20261228.md`.

Six official-channel broadcast/official-statistics pairs are sourced, with three
proposed training games, one development game and two reserved end-to-end tests.
Usable-file access, training permission and continuous court coverage remain
unverified. No online footage was downloaded or used. See
`ml/docs/online_game_shortlist_20261228.md`.

Worker shot/play adapters now preserve supplied event timestamps instead of
rounding to centiseconds. This prevents distinct synthetic identities from
merging and rejects outside-window plays previously admitted by rounded bounds.
Eight regression methods reproduce six failures and one error before the fix;
all 900 ML/worker tests pass afterward. A synthetic actual-worker-JSON to backend
collector probe preserves exact times, unknown scoring and category coverage.
No source-PTS or accuracy improvement is claimed. See
`ml/docs/event_time_integrity.md`.

Browser multipart uploads now obtain a fresh signature for a part rejected with
storage HTTP 403 before its next bounded retry. Other failures keep their URL,
failed renewal POSTs are not replayed, and cancellation/four-attempt limits are
preserved. All 32 upload checks, full frontend reliability, TypeScript and
targeted lint pass offline. No live/browser/R2 verification is claimed. See
`aim-app/UPLOAD_CONTROL_RELIABILITY.md`.

Offline jersey-color checks now reject malformed/non-finite Lab references
before capture acquisition and abstain on exact distance ties, including two
identical references matching the torso. Previously these cases could select
group 1 without evidence. The existing uncertainty threshold is unchanged;
synthetic controls cover clear/uncertain colors and capture cleanup. See
`ml/docs/player_color_integrity.md`. No real-film accuracy gain is claimed.
All 892 ML/worker tests pass with OS network denial after this follow-up.

Offline shooter attribution now preserves valid gather evidence at timestamp
zero instead of using a later shot-relative window and potentially selecting
another player. Six synthetic methods reproduce three earlier failing checks;
positive/missing gather and free-throw controls remain unchanged. See
`ml/docs/player_gather_time.md`. This is not a production jersey-recognition or
measured accuracy claim.

The updated pipeline passes all 889 ML/worker tests. Track-only comparison of
the two existing development games preserves every attribution output and all
nine bound input hashes; no film is read. Backend/frontend verification remains
the full passing checkpoint listed next.

Backend publication now enforces the worker's existing exact event-identity
uniqueness rule. Duplicate shot/rebound payloads are rejected before replacing
prior results, rather than being counted twice. Five synthetic regressions
reproduce four previous failures; all 97 focused tests pass. Distinct teams,
types and exact timestamps remain valid. See
`backend/docs/worker-event-uniqueness.md`.

The complete offline checkpoint passes all four checks: 741 backend tests,
frontend reliability, TypeScript and 883 ML/worker tests, with OS network denial
and isolated test configuration. This does not verify a live release.

The three-point evaluator now reads comparison totals only from the exact game
block. Missing team data and prefix-match IDs can no longer silently substitute
another game's totals. Four synthetic tests reproduce the previous failures;
valid exact-game controls remain unchanged. This follows the pushed abstention
and unresolved-total fixes in `c998a10` and `7e21854`.

## Remaining priorities

- Continue checking production model/event boundaries with synthetic repros;
  fixes to measurement do not establish better basketball predictions.
- Confirm the authorized deployment/database target, backups and migration
  rollout through `0023`, then verify compatible backend, frontend and worker.
- Verify storage, email, signed playback and a full authorized coach walkthrough,
  including mobile behavior and recovery. No live deployment is certified here.
- Obtain independent unseen-film labels and measure event recall, point-value
  coverage, attribution and correction burden. Existing games are development
  data, not independent holdouts. Review remains optional; assists/steals hidden.

The newly authorized smoke uses existing labeled frames, not real-film decoding
or the online shortlist. No live migration or manual deployment was performed.
Source pushes are not proof of successful deployment or improved model accuracy.
