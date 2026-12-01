# Event worker source-film binding

## Backend integration

The backend passes the refreshed upload's exact original R2 key as `film_key`
when dispatching event extraction. Collection rejects any reported non-null
`film_key` other than that upload's original or playback-proxy key before
replacing events. Omitted/null reports remain compatible with old or no-film
results and do not prove source identity. See
`backend/docs/worker-artifact-binding.md` for the complete collector contract.

Three backend regressions failed before integration: exact-source dispatch,
refreshed-source dispatch, and rejection of another film's reported source.
Original/proxy/no-film compatibility controls also pass. This changes reference
consistency, not measured basketball accuracy. Backend and worker source must
reach their respective deployments through the normal release process; pushing
these files does not deploy either service.

## Worker behavior

`make_events(..., film_key=...)` already accepts an explicit storage key and
forwards it to `_make_events`. A nonempty explicit key remains authoritative:
the worker skips discovery, downloads that exact key, and passes its temporary
local path to `shot_events.build_events`. The source key is retained as
`film_key` in the stored and returned event document. A failed explicit download
does not trigger discovery of another source.

Legacy callers and the current CLI omit `film_key`. Their fallback discovery now
recognizes only these case-sensitive tracks-key formats:

- `<stem>.tracks-<model>.json.gz`, with a nonempty model suffix, using the last
  `.tracks-` delimiter after removing `.json.gz`.
- `<stem>.tracks.json`, removing only that final suffix.

The stem must be nonempty and name a file rather than end in `/`; the modern
model suffix cannot contain `/`. Dots and hyphens in source stems and model
suffixes are preserved, including earlier `.tracks-` text in source keys.
Unsupported names abstain without listing storage. In particular,
`.tracks-<model>.json` and `.tracks.json.gz` are not supported discovery formats.

Discovery lists objects under `<stem>.`, following all continuation tokens.
Only an object with exactly the same stem and one of `.mp4`, `.mov`, `.m4v`,
`.mkv`, or `.avi` is an original candidate. Extension matching is case-insensitive;
stem matching is case-sensitive. Related names such as `<stem>.other.mp4` do not
qualify. A `.proxy-` substring within the source stem no longer disqualifies an
otherwise exact original.

A single distinct original wins, including when it appears after a proxy on a
later page. Multiple distinct original keys are ambiguous: discovery returns
no film, even if a proxy exists. With no originals, only the exact,
case-sensitive `<stem>.proxy-720p.mp4` key qualifies as a proxy fallback. Duplicate
appearances of the same key do not create ambiguity. A truncated listing with a
missing or repeated continuation token also abstains; it does not trust an
original or proxy from an incomplete listing.

## Failure and compatibility contracts

No `_make_events` download/error behavior or event rules needed changing. A
listing or download exception keeps the existing no-film behavior: the builder
receives `None`, event output is still uploaded, and `film_key` is `None`. An
interrupted download may have created a partial temporary file, but its path is
not passed to the builder and the temporary directory is removed on exit.

Tracks loading still supports gzip based on the `.gz` ending and plain JSON
otherwise. Existing modern and legacy event output keys, jersey arguments,
returned builder data, and timing fields are unchanged. The existing builder
contract without film keeps field goals as `fg2` and uses the tracker's team
split for possession events at lower confidence. These changes do not alter
thresholds, classification, inference, stat reconciliation, or model weights.

## Offline validation

From the repository root:

```sh
python3 -m unittest worker.test_film_source -v
```

The tests parse the actual `worker/film_worker.py` AST, compiling only its
`VIDEO_EXTENSIONS` assignment and the actual `_find_film`, `_make_events`, and
`make_events` function bodies, with deployment decorators removed. This avoids
importing Modal or constructing its images. Storage, the event builder, and
Sentry are synthetic doubles; film placeholders are arbitrary bytes in temporary
files, not videos. No inference, network, live storage, installs, or deployment
is involved.

Before the fix, the initial 17-test suite reported 23 failures (including
subtest failures), reproducing legacy suffix handling, early delimiter
truncation, loose-prefix selection, unsupported-name selection, ambiguity, and
missing pagination. Existing explicit-source and no-film/download-failure
contracts passed. The final suite adds composed discovery-to-event checks and
later-page proxy/duplicate-key cases: all 20 tests pass with the command above.

## Limits

Exact-name fallback is conservative discovery, not proof of provenance. Even a
unique matching key may have been replaced since detection. This does not check
object versions, content hashes, dimensions, timestamps, decoding, or whether a
supplied explicit key is the correct film; authoritative source binding remains
the caller's responsibility. Listings are not a transactional snapshot and
concurrent storage changes can still race discovery or download. A valid but
unreadable downloaded video remains the event builder's responsibility.

The tests verify worker wiring and synthetic failure behavior, not real media,
Modal deployment, or live storage compatibility. They do not exercise the real
event classifier or establish any event/stat accuracy gain. Backend propagation
of the upload's source storage key is a separate integration concern.
