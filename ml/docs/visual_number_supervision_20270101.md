# Visual number labels versus roster identity — January 1

## Corrected data policy

A roster mismatch must not rewrite or invalidate an explicit human visual digit
label. If a reviewed crop reads `0`, the digit-recognition target is `0`, even
when supplied roster context lists `00` instead. The mismatch **does** prevent
unverified player mapping. A readable digit, roster match or team-unique number
does not by itself verify a player's identity.

The earlier exports conservatively quarantined four single-zero crops from
training. That was unnecessarily restrictive for **number-only supervision**.
They remain unchanged historical receipts, including the fixed eight-crop
adaptation experiment and its negative results. A separate corrected export
now preserves all twelve explicit readable visual labels across the two packets.
The eight unreadable/uncertain crops still have no digit training target.

`ml/tools/jersey_supervision.py` enforces this separation. It requires explicit
human approval and a supported exact number string; it preserves single/double
zero, rejects contradictory unreadable/uncertain targets and malformed inputs,
and never emits a verified identity. Optional roster context records a conflict
only. It is not a whitelist for deciding whether reviewed pixels can supervise
a number reader. No inference-time roster or identity policy is relaxed.

## New export and limits

The private `number-supervision-v1/corpus.json` has twelve verified visual number
targets, including the four single-zero labels, and eight excluded uncertain or
unreadable crops. All records keep team/player identity unset. Source/crop hashes
and previous review receipts are bound; original review packets and prior
quarantine manifests remain untouched. Train/evaluation splits remain unassigned.

This export does **not** authorize changing zero labels to double zero, using
uncertain guesses, counting roster context as visual recognition, or presenting
same-game selected crops as an untouched holdout. The previous tiny head-only
candidate remains rejected; no additional training loop was run merely because
four number targets became available under the corrected separation.

Private evidence lives under the gitignored
`ml/data/experiments/calvin-trine-varied-approved-20270101/` directory:
`export_number_supervision.py`, `number-supervision-v1/corpus.json` and
`number-supervision-v1-verification.json`. No images or labels are committed.

Eleven synthetic policy tests cover zero preservation, roster conflicts without
label rejection, missing/empty roster context, identity abstention, uncertain
and unreadable exclusions, invalid review fields and non-mutation.
