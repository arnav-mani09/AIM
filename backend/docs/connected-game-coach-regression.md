# Offline connected-game coach regression

Run only this composed regression from `backend`:

```sh
.venv/bin/python -m unittest tests.test_connected_game_coach_workflow -v
```

Discovery uses `tests.isolated_suite`: application imports run only in its
sanitized, dotenv-disabled, network-blocked child. The existing import-selection
fixture supplies in-memory SQLite, synthetic authentication and mocked import
launch/preflight; storage references and import-worker results are synthetic.

One workflow composes keyed game creation and response-loss-style replay among
same-matchup games on different dates, explicit selected-game link import and
replay, mocked worker handoff preserving association, and coach linking of
previously unassociated retained film. It compares all persisted upload columns
except `game_id` and every event/segment column before and after linking, then
checks member and outsider rejection without mutation.

Limits: response loss is modeled by replaying an already committed request, not
an interrupted socket. Auth is dependency-overridden, not JWT verification.
The import launch and processing start are mocked; this does not validate real
storage, worker inference/publication, browser behavior, migrations, PostgreSQL
concurrency, or deployed readiness. Ordinary members are denied the coach PATCH;
this does not claim that member film import is forbidden.
