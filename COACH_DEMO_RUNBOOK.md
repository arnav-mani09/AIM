# Coach demo acceptance runbook

Use this to decide whether a coach can actually test AIM, not just whether the
code compiles. No live acceptance step below has been completed by writing this
document. Record results for the exact release being tested.

## Scope and prerequisites

- Start with direct MP4/MOV upload. Link import is optional and must pass its
  own configured-provider gate; ordinary Hudl watch pages are not supported.
- Use film you are authorized to upload, a coach account, a second invited team
  member, and an outsider account with no access to that team.
- Obtain operator confirmation of the intended database and reviewed migration
  rollout through `0023`. Never infer the production target from a local DSN.
  Revisions `0019` and `0020` are required for keyed team and game creation;
  revision `0021` is required for keyed segment saves and publication, and `0022`
  for keyed manual/review additions and team swaps. Revision `0023` adds explicit
  manual/CSV possession ownership. `/ready` resolves mapped ledger/possession
  columns, but does not verify constraints, migration history or the full release.
- Confirm compatible frontend, backend and worker releases, working verification
  email, R2 upload CORS and playback signing, and worker secrets/codecs/capacity.
- Choose an operator who can diagnose failed jobs and roll back the release.
  Do not invite a pilot cohort before the gates in `LAUNCH_CHECKLIST.md` pass.

## Repeatable local checks

From the repository root, with the existing frontend dependencies and both
Python virtual environments installed:

```sh
python3 tools/check_coach_demo.py
```

Select a smaller check while iterating:

```sh
python3 tools/check_coach_demo.py --suite backend
python3 tools/check_coach_demo.py --suite frontend --suite pipeline
python3 -m unittest discover -s tools -p 'test_*.py'
```

The runner uses an allowlisted environment with synthetic backend configuration,
disables backend dotenv loading before application discovery, blocks Python
socket connections/DNS, and uses macOS `sandbox-exec` network denial when
available. Chat and composed worker regressions run each case in a fresh child
with their own Python network/DNS guards and disabled dotenv before app imports,
so discovery cannot retain their application configuration. Without the OS
sandbox, other child processes and frontend commands are not network-isolated;
Python monkeypatches are not an OS security boundary.
Dependencies must already be installed; this command
does not install packages, migrate a database, deploy, or run real film inference.
It executes backend discovery, frontend reliability harnesses/TypeScript, and
combined ML/worker regressions. Failed checks produce a nonzero exit code.

These are local implementation checks, mostly synthetic. They do not establish
real email delivery, browser usability, large-file transport, signed playback,
production database compatibility, worker availability, or basketball accuracy.
Production frontend build verification remains the separate command documented
in `LAUNCH_CHECKLIST.md`.

## Operator release checkpoint

Run the read-only probe with the intended deployed commit (not automatically
the current local checkout):

```sh
backend/.venv/bin/python backend/tools/release_probe.py \
  --base-url HTTPS_ORIGIN --expected-commit EXPECTED_SHA --json
```

Replace both placeholders. It checks health/commit and scoped film-database
readiness only; it neither authorizes migrations nor certifies the full release.
If it fails, diagnose the target/deployment before inviting coaches. Never
bypass `/ready` to turn the demo green.

## Coach acceptance session

Use the actual supported browser on desktop and repeat core navigation/playback
on a phone. Record pass/fail/blocked and elapsed processing time per step.

| Step | Action | Required observation |
| --- | --- | --- |
| 1. Account | Register, receive verification email, verify, sign in, sign out and back in. | Real delivery and successful authentication; expired/invalid verification has an actionable recovery path. |
| 2. Team | Open Team workspace (`/dashboard?tab=teams`), create a team and invite the second account. With an operator, deliberately lose a create/accept response and retry while the same form stays mounted. | Keyed create returns the original workspace; accepted invite returns the original membership without another use. A changed draft/new identity is a separate creation. Reloads lose the client key: inspect memberships first. |
| 3. Roster | As coach, add/edit names and jerseys, including `00`; try a duplicate jersey. Interrupt a save response after commit. | Values persist; uncertainty triggers one read-only roster check, not a repeated write. Exact saved values can acknowledge recovery; otherwise the draft and useful error remain. Locks release after bounded waits. Member can view but not manage roster. Roster remains optional. |
| 4. Game | Open Games, create a dated game; with an operator, lose the create response and retry the unchanged mounted form. Create another game with the same matchup but a different date. In Game film, explicitly select the intended dated game. | Retry returns the original game; changed draft is a separate intent. Selector labels distinguish date and ID, and no first game is silently selected. Title/opponent and film association remain correct after reload. |
| 5. Upload | Upload an authorized full game. Pause/resume before transfer completes; interrupt connectivity briefly. | Progress and recovery are actionable; accepted completion does not create a second library row. Keep the tab mounted while transferring. |
| 6. Reopen | After transfer is accepted, leave/reopen Game film and refresh. | Server-side processing continues independently; the library accurately distinguishes preparing, ready and failed states. |
| 7. Playback | Open the film and play beginning, middle and end; seek repeatedly. Recover from a media failure after seeking deep into the game, including during a segment preview. | Actual video/audio load; timeline and duration are aligned. Retry refreshes playback and restores the saved position, clamped to the new duration, without autoplay. Preview still stops at its boundary after recovery. |
| 8. Clips | Add a bounded segment, preview and publish it; open the published clip as both coach and member. With an operator, lose save/publish success responses and explicitly retry unchanged. | The clip belongs to the correct team/film and stops at its end. Retries recover the original segment/clip IDs without duplicates; a deliberate new operation may use the same range. A failed DELETE reconciles confirmed absence without automatically replaying deletion or removing unrelated rows. |
| 9. Stats | From Games and Game film, open each linked film's Automatic stats & plays without completing optional review; also open Manual game possessions. Repeat with two films linked to one game. | Every film links to its own review with the right team; no first-film shortcut or mixed totals. Manual recorded possessions remain a separate source and may be empty when automatic shots exist. Unknown/partial values are explicit, not fabricated zeroes or automatic two-point values. |
| 10. Correction | Optionally correct a shot's make/miss or point value and revisit game/season/scouting views. | Saved correction propagates consistently; unrelated unknowns remain unknown. No mandatory review gate. |
| 11. Season | Open Season overview with one game, then multiple games. | Team scope is correct; aggregate rates use available counts and explain missing coverage. |
| 12. Scouting | Select games under Scouting and switch between opponent and our-team views. | Report reflects selected games/team; empty/failed reports have honest, recoverable states. |
| 13. Ask AIM | Ask about available shooting data and ask an unsupported question. In film context, follow any available timestamp citation. | Grounded answers or explicit insufficiency; citations seek the correct film. No invented score/player identity. |
| 14. Isolation | Use the outsider account to request known team film, clips, stats and playback; switch between two legitimate teams. | Outsider is denied, no signed URL leaks, and switching teams does not show the previous team's data. |
| 15. Recovery | With the operator, exercise a failed processing attempt and explicit retry/recheck. Repeat a stats rerun with saved results and an interrupted response. | Useful error, retained available scores/coverage during pending or failed reruns, and absent output remains unavailable. A stalled response releases controls and reconciles status; no duplicate source upload or silently repeated costly request after ambiguity. |

For an unassociated existing film, use the coach/admin library action to select
the correct dated game. Verify it appears under that game without re-uploading
or changing analysis/segments. An ordinary member must not receive this action
or be permitted to invoke the recovery API. The current library action only
links unassociated film; backend relink/unlink support is not exposed there.

If optional link import is enabled, repeat explicit game selection with a
provider-supported direct link. During an unresolved import, switch team/account:
the replacement scope must not retain the old loading lock, and late old results
must not overwrite its feedback or release a new request's lock. Return to the
original scope and retry the unchanged draft only after checking the library.
This is separate from retaining a paused device-upload session.

Cross-reload or cross-device resume of an incomplete device upload is **not**
promised. Leaving the page is safe after accepted transfer, not while bytes are
still uploading. Suggested segments may be fallback ranges, not detected plays;
video readiness is not evidence of completed detection or accurate statistics.

## Feedback and evidence

Record only non-sensitive information in a release/test note:

```text
Release: frontend/backend/worker commit identifiers
Operator + tester + test date/time/timezone:
Browser/device:
Authorized film reference: private tracker ID only (no video or signed URL)
Scenario number:
Result: PASS / FAIL / BLOCKED / NOT RUN
Expected / observed:
Time to accepted upload / playable video / available stats:
Recovery attempted + result:
Issue owner + next action:
```

Do not commit credentials, invite tokens, source download links, signed playback
URLs, private film, or identifying coach/student information. Keep sensitive
screenshots and operational logs in an access-controlled support channel.

## Go/no-go and honest demo framing

All core session steps must pass on the intended deployed release before an
unassisted pilot. Mark configuration-dependent features blocked/not offered
rather than presenting them as working. A guided engineering demo with known
failures is not a verified pilot release.

Describe output as film-derived drafts with explicit coverage/uncertainty.
Do not claim complete box scores, universal Hudl sync, reliable automatic player
identity, or validated assists/steals/pace. Independent full-game labels and
missed-attempt evaluation are separate accuracy gates; see
`ml/docs/full_game_eval.md`. Review is an optional correction tool, not a way
to shift an unsupported automatic-accuracy claim onto the coach.
