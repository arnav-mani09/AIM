# Film-to-game association boundaries

Direct uploads accept an explicit `game_id` only when the film's team is the
game's home or away team. Foreign, missing, and legacy teamless game IDs return
the same `404 Game not found` before multipart storage creation or upload-row
creation. An explicit authorized game remains usable even when its matchup is
ambiguous or the film title is unrelated.

Automatic association uses the same policy for direct uploads, link imports,
and linking existing film after game creation:

- Only games involving the film's team are candidates.
- Matchup text must occur as a complete normalized phrase in the title/notes.
  Normalization ignores case and punctuation, not word boundaries.
- Exactly one candidate must match. Repeated matchups and text mentioning
  multiple eligible games remain unlinked; scheduled date/newest order never
  breaks ties. No date is inferred from free text.
- Late linking considers only unlinked uploads belonging to either participant.
  Existing links remain unchanged, and games without either team link nothing.
- Late linking explicitly flushes pending rows before querying because production
  sessions use `autoflush=False`. This makes pending games and duplicate matchups
  visible without depending on a query-triggered flush.

Import source URLs remain secret request values: association reads only title,
notes, and team ID, and does not store or return the source URL. Import validation,
dispatch, recovery, and row-lock behavior are otherwise unchanged.

## Local regression checks

From the repository root, using the existing environment (no live database):

```sh
PYTHONPATH=backend backend/.venv/bin/python -m unittest discover -s backend/tests -p test_game_matching.py
```

The tests use in-memory SQLite with `autoflush=False`, mocked storage/dispatch,
and a network-connect guard. They cover home/away participation, foreign and
legacy IDs, repeated matchups, unrelated/partial titles, notes normalization,
late linking including pending rows, game creation, and import response secrecy.

## Limits

This is conservative text matching, not semantic matchup identification. It
does not repair existing associations, add date-based disambiguation or new UI
inputs, or guarantee serialization against concurrent game creation/team edits.
SQLite regressions do not validate production database locking or live storage.
