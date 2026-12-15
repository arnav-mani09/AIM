# Jersey report publication and small review selections

The OCR report wrote its `.jerseys.json` before reading the selected track/team
context. An unknown track or invalid color context could therefore replace an
existing valid artifact and then raise. Empty/unassigned reports also required
two color centers even though no team name was needed. Hand-check generation
requested an exact sample size and two nonempty image batches, so zero or one
available numbered track failed as well.

Reports now reject unknown track references and construct their track/team
summaries before publishing number evidence. Empty/unassigned reports need no
invented color/team context. Review samples are capped to available numbered
tracks; an empty selection does not read crop files or write images, and a
single selection writes one nonempty sheet. Existing valid votes and color-based
Valley-label heuristics are unchanged.

```sh
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env PYTHONDONTWRITEBYTECODE=1 ml/.venv/bin/python \
  -m unittest ml.tools.test_jersey_report_integrity -v
```

Seven synthetic tests reproduced one failing assertion and six errors before
the changes; all pass afterward. The cases cover empty/unassigned reports,
unknown tracks, invalid context, prior-artifact preservation, valid votes,
empty review requests and a single available synthetic JPEG.

This is pre-publication validation, not atomic filesystem replacement or a
transaction spanning optional review sheets. An image-writing failure can still
occur after valid number evidence is published. Track membership does not prove
source-film identity or bind same-length historical crop/read artifacts by hash.
No historical private artifacts, OCR, inference, real film or network were used;
no improved player-ID accuracy is claimed.

## Declared observation rate

The OCR crop gate and report also interpreted every 30 observations as three
seconds. Both now use positive finite document FPS. The existing three-second
gate is preserved in time units, not retuned; 10-FPS selection/reporting is
unchanged, while a missing rate retains that legacy interpretation. Invalid
explicit rates fail before publication or crop selection. Source-video FPS is
still separately validated by the crop decoder.

Three further tests reproduced ten failing assertions/subtests: 20-FPS minute
reporting, the three-second gate at 5/10/20/50 FPS, and invalid-rate preservation.
All ten report-integrity tests pass after both fixes. Declared FPS remains trusted
metadata, not independently verified source PTS or real-world player screen time.

A further synthetic regression covers a valid known jersey number on an
`unsure`-team track when no two-color clustering exists. It previously failed
at color-center indexing. Such a report now keeps its jersey evidence under the
existing `unsure` label without inventing centers or a team identity. Invalid
known-team color context still fails before publication. All 11 report tests pass.
