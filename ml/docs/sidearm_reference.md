# Official Sidearm basketball references

`ml/tools/sidearm_reference.py` parses saved official stats HTML using only the
Python standard library. It does not fetch anything, follow links, load page
subresources, access recordings, decode media, run inference, or train models.
CLI output is create-only, mode `0600`; existing output is never overwritten.

## Usage

From the repository root:

```sh
python3 ml/tools/sidearm_reference.py \
  ml/data/intake/calvin-trine-recording-20261229/official-boxscore.html \
  ml/data/intake/calvin-trine-recording-20261229/official-reference.json \
  --source-url 'https://calvinknights.com/sports/mens-basketball/stats/2024-25/trine-university/boxscore/7660' \
  --expected-period-scores '{"Calvin":[38,32],"Trine":[17,36]}'
```

The output already exists for this intake. Choose a new output path for another
run. Input and output parent directories must exist. Expected period scores are
optional for other games, but recommended to bind references to the intended game;
without them, checks establish internal consistency only. The library entry point
is `parse_reference(raw_bytes, source_url, expected_period_scores)`.

## Event and identity contract

- One event per desktop HTML data row in a `play-by-play` table. Mobile cells are
  retained in `source_cells` for audit, never counted or used to infer events.
  Identical same-clock plays remain separate events.
- Preserve period index, original caption, raw clock, team, action, complete
  description, and raw player name. Source identity includes one-based table and
  row indices (including headers), HTML line number, and any HTML row ID. Reference
  IDs identify the exact source snapshot, not cross-page identities.
- A raw `--` explicitly inherits the preceding explicit clock **within the same
  period**, with `clock_inherited: true` and `clock_source_reference_id` pointing
  to that explicit row. This is not an independently observed time. An initial
  `--`, invalid clock, or increasing within-period clock fails. No interpolation
  or recording time is computed.
- Box names exclude repeated mobile jersey spans. Jerseys remain strings,
  including `00` and `05`. Player matching removes whitespace and folds case
  only, within the source team; no fuzzy, surname-only, jersey-inferred, or
  cross-team match is attempted. Team actions retain null player references.
  Unmatched non-scoring names remain explicit null references; unmatched scoring
  players fail reconciliation.
- Preserve `data-label` box stats as strings, player rows, team totals, and their
  source-row identities. Team-only box rows are not player identities.

## Fail-closed scoring checks

Require exactly two full-game team boxes and one official period-score summary.
Check shooting arithmetic, player shooting sums against team totals, summary
arithmetic, expected period scores when supplied, scoring-row scoreboard
progression, scoring makes per period, final scores, and each individual player's
FG/3PT/FT makes and points. Non-scoring rows with populated score cells must also
agree with the running score. Supported makes are `GOOD FT`, `GOOD 3PTR`,
`GOOD LAYUP`, `GOOD JUMPER`, `GOOD DUNK`, and `GOOD TIPIN`. Unsupported or ambiguous
scoring fails instead of constructing replacement events.

Supported HTML is the classic nine-cell Sidearm desktop play-by-play layout with
explicit team headers and ordered captions such as `Play By Play - 1st Half` or
numbered `Period`/`Quarter`. Unnumbered or overtime captions, modern/alternate
layouts, malformed tables, missing boxes, ambiguous identities, and unexplained
score corrections are unsupported and fail. This is reusable within that contract,
not a claim of universal Sidearm compatibility.

## Offline synthetic validation

```sh
PYTHONPATH=ml/tools python3 -m unittest ml/tools/test_sidearm_reference.py -v
```

All 16 synthetic tests pass. They do not use the network, private game HTML,
recordings, or private JSON. Coverage includes mobile separation, duplicate free
throws, inheritance and period reset, provenance/hash, leading-zero jerseys, team
actions, requested-game mismatch, individual scoring mismatch, bad score/box/
summary data, ambiguous rows, unsupported actions, missing periods, duplicate boxes,
invalid captions, and malformed HTML.

## Separate real-reference reconciliation

The official Calvin–Trine February 22, 2025 stats page above was fetched as HTML
only. No linked video, audio, image, script, or other subresource was downloaded.
Private, git-ignored artifacts, both mode `0600`:

- `ml/data/intake/calvin-trine-recording-20261229/official-boxscore.html`
- `ml/data/intake/calvin-trine-recording-20261229/official-reference.json`

The raw response is 1,078,302 bytes with SHA-256:

```text
09cac3e82959e5be2d8d83f281b9c40e2ce89ee52f0de77443dece33d0cd73f5
```

The real-reference run passes independently of the synthetic suite:

- 507 desktop events: 268 first-half and 239 second-half rows.
- 87 inherited clocks; 68 scoring makes.
- Calvin: 38 + 32 = **70**; Trine: 17 + 36 = **53**.
- All 19 box player references (9 Calvin, 10 Trine) have reconciled FG/3PT/FT
  makes and points, including Calvin jersey `00`.
- The 20 null player references are explicit `TEAM` actions: team/deadball
  rebounds, timeouts, and one team turnover; no real player's name is unmatched.

Rebounds, assists, fouls, turnovers, blocks, steals, attempts, minutes, and other
non-scoring fields are **not event-reconciled**. Scoring reconciliation does not
prove that every official play description or attribution is correct.

## Exposure and recording limitations

This game is **development/exposed**, not an untouched holdout. JSON records
`recording_aligned: false` and `untouched_holdout: false`. Official references are
not verified true labels, recording timestamps, frame annotations, or detector
evaluation outcomes. Same-clock events and inherited clocks provide no evidence
of frame-level timing. No game video was accessed, decoded, inspected, inferred
over, or used for training in this work. Later alignment or human verification is
a separate task and must not silently turn these references into true labels.
