# Offline shooting insight point availability

## Scope

This change is confined to `ml/tools/insights.py` and its new synthetic regression
tests. The separate `unknown_point_value_contract.md` describes a proposed wider
integration, not an implemented production contract. Nothing here changes worker,
backend, frontend, event kinds, thresholds, classifier heuristics, film
interpretation, retention, or confidence policy. In particular, this does not
emit `fg_unknown` into a worker interface.

The actual offline input is `<game>.v4.threes.json`, optionally accompanied by
player stats, possession, and jersey JSON. `load_game` accepts recorded FG values
2, 3, or null/missing. Unsupported nonnull values raise `ValueError` rather than
being guessed or silently mapped to two. FT value remains one. A supported 2/3
call remains known even without margin, feet, or takeoff evidence; this patch
does not reclassify it. Existing team/kind filtering and player-confidence rules
are unchanged.

## Failures demonstrated before source edits

The first six tests were added and run against the original source before editing
`insights.py`: **three assertion failures and three errors**.

- A temporary threes input with `points: null` loaded as numeric value 2, not null.
- The existing-style record `value=2, value_known=False, pts=2` still entered the
  two-point split.
- A known made three plus an unresolved miss reported 3PA rate 0.5 instead of
  unavailable, because the unknown attempt had been counted as a two.
- The other three tests exercised the intended nullable made-shot representation;
  the old counter raised `TypeError` while adding null points. These errors show
  that removing the loader fallback alone would not be a complete fix.

These are accounting/availability regressions on synthetic CPU inputs, not
recognition or accuracy measurements.

## Counting and exact totals

`load_game` now preserves null FG `value` and `value_known=False`. Its made-shot
`pts` is null for unresolved value; an unresolved miss has exactly zero points.
Unresolved value cannot establish a named 2/3 zone, even when stale geometry is
present: it uses the existing `unknown` zone, not a new zone or event kind.
Known values with unavailable geometry still use that same unknown-zone bucket;
unknown location and unknown point value remain independently represented by the
value fields/counters.

`count_shots` retains all FG attempts and outcomes, including unresolved ones.
It derives scoring from value/outcome rather than trusting cached shot `pts`.
An explicit `value_known=False` overrides a legacy numeric fallback. Known numeric
values without the flag remain supported; null values cannot become known merely
because the flag is absent or true.

The additive `Counter` uses numeric point keys (`pts`, `z_*_pts`,
`pts_second_chance`, `pts_transition`, `pts_off_to`) as **known subtotals**, with
matching `<key>_unknown_makes` counts. These raw counters are intermediate reducers,
not exact report totals. `exact_points` returns null when that specific scope
contains an unresolved made FG. Summing both subtotals and unknown-make counters
preserves availability across games; null is not inserted into `Counter.update`.

Two reconciliation identities hold for each team/player/rollup:

```text
fga = fg2a + fg3a + fga_value_unknown
fgm = fg2m + fg3m + fgm_value_unknown
```

Unresolved attempts are never added to either known-value split. Existing
second-chance precedence over transition, FT context handling, off-turnover
overlap, and timing denominators are preserved. Uncertainty only affects the
point scopes containing the unresolved make, not unrelated teams, players,
zones, or possession events.

## Report availability rules

- Exact points, TS%, offensive PPP: null if the relevant own scoring scope has
  an unresolved make. Defensive PPP uses the opponent's availability instead.
- eFG%: null if any FG make has unresolved value. An unresolved **miss** cannot
  affect its numerator and does not make eFG unavailable.
- 3PA rate and exact team 2PT/3PT make-attempt strings: null if any FG attempt has
  unresolved value. Their known split subtotals remain explicit.
- Player `fg3a`: null for unresolved attempts; `fg3m`: null for unresolved makes.
  Known player split counts remain available separately.
- FG/FT totals and rates, attempt shares, FT rate, possession counts/formulas,
  turnover/rebound rates, timing, and sample-size rules are unchanged.
- No attempts still means null rates where denominators are zero, but exactly
  zero recorded points. All unresolved **misses** still mean exactly zero points,
  eFG 0%, and TS 0% with nonzero denominators. A zero known subtotal with unresolved
  makes is **not** an exact zero total.

All-known formulas and numeric results remain unchanged. Rates are recomputed
from summed counts, not averaged across games or calculated only on known-value
attempts.

## Output compatibility

Commands, arguments, output filenames, and game/scout JSON and text writing remain
unchanged. There is no production API schema change. Offline consumers must now
accept the following deliberate nullable/additive output changes:

- Team `pts` and zone/context point stat objects retain `value/source/trust`, and
  add `known_subtotal` and `unknown_makes`; `value` may be null.
- Team `fg2`/`fg3` stat objects add a `known_subtotal` make-attempt string; `value`
  may be null. Team/player reports expose `fga_value_unknown` and
  `fgm_value_unknown`.
- Player `pts`, `fg3a`, and `fg3m` may be null; `pts_known`, `fg3a_known`, and
  `fg3m_known` are explicit known subtotals.
- Existing rate stat values may now be null for unavailable numerators, not only
  zero denominators. Trust labels are not availability flags.
- Scout prose prints unavailable values and labels known subtotals; it no longer
  converts missing 3PA rate into 0%. Player sorting retains attempt priority and
  uses known points as the secondary key, not an invented exact point total.
- `--hudl` preserves the reference totals and known-value formulas, gates the same
  AIM rates/splits/scoped points, displays null as `unavailable`, and adds a known
  subtotal row when the AIM total is unavailable. Paint points remain the sum of
  the recorded rim/paint buckets, not an estimate for unknown-location shots.

Previously generated insight documents are not migrated; regenerate them from
source JSON. `scouting_text` consumes the current `build` output, not arbitrary
older saved report shapes. Raw `count_shots` callers must use `exact_points`
instead of presenting an intermediate subtotal as an exact total.

## Validation and limitations

On this macOS checkout, run with OS-level network denial:

```sh
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env PYTHONDONTWRITEBYTECODE=1 ml/.venv/bin/python -m unittest \
  ml.tools.test_insight_point_availability \
  ml.tools.test_insights \
  ml.tools.test_point_geometry_integrity -v
```

Result: **56 tests pass** (14 new availability tests, 11 existing insights tests,
31 existing synthetic geometry tests). The new suite additionally forbids socket
creation. It uses only constructed records and temporary JSON/text files,
including both CLI paths, mocked Hudl totals, independently scoped point contexts,
and all 36 two-shot combinations of known/unknown value and make/miss. The existing
geometry suite mocks capture/frame access: no real film is decoded. No inference,
network, installs, live state, training, commits, or delegation are involved.

Availability describes the recorded inputs, not full-game completeness or ground
truth. This cannot detect a wrong but nonnull classifier value or reconstruct
unknown physical shot locations. Existing possession/geometry/player uncertainty
and trust labels remain. No accuracy-gain claim is made. Existing game fixtures
are development data, not holdout evidence; the new tests do not consume them.

## Parent output-language follow-up

The parent added a fifteenth regression that reproduces the old report's
unsupported “mostly right”/“close to Hudl” accuracy assurances. Scouting prose
and trust-level descriptions now explicitly describe model estimates as not
independently verified. Existing trust-level keys are preserved for consumers;
they remain heuristic categories, not measured probabilities. The test fails
before this wording correction and passes afterward. Original failing output:
`/tmp/aim-offline-prose-before.log`.

The complete offline worker/ML suite passes 527 tests, plus seven existing
rescan-safety tests run in an import-isolated interpreter (534 total). Socket
connections were forbidden. Log: `/tmp/aim-current-model-suite-final.log`.

A cached-only comparison against `7409e6b` preserves FGA/FGM/FTA/FTM for both
teams in Mitty and Riordan. Thirty-eight cache-family input files retain their
hashes. Three unresolved made FGs in the cached Mitty opponent inputs and one
in the Riordan Valley inputs now leave exact point totals unavailable instead
of silently scoring two each; known subtotals remain available. Neither a
cached nonnull call nor the new subtotal is ground truth. This changes report
accounting, not detections or classifications. Machine-readable inputs and
comparisons: `/tmp/aim-insights-cache-availability.json`.
