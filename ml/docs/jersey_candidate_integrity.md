# Jersey model candidate validation and tied probabilities

The model voter used the first candidate after roster filtering. Two allowed
numbers with equal probability (for example `12: .45`, `23: .45`) could therefore
give two confident agreeing crop votes to whichever candidate came first. The
roster's existing .425 cutoff made this possible even for a normalized probability
distribution. An out-of-order unique winner also lost to the first candidate.

The voter now selects the unique highest-probability allowed number; a crop tie
abstains. Roster filtering still precedes winner selection, and existing crop
cutoffs and track-majority rules remain unchanged. No probability renormalization
or minimum-margin heuristic was introduced.

Candidate lists are also validated before filtering/voting. Each entry must be
one unique ASCII jersey label (`0` through `99`, or distinct `00`) and a finite
non-boolean probability in `[0, 1]`. Malformed shapes, repeated numbers, and invalid
probabilities fail explicitly rather than producing an identity or incidental
type errors. Valid legacy single-pair rows remain supported. This does not
validate a full probability distribution's sum or bind positional predictions
to a specific checkpoint or same-length crop artifact.

```sh
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env PYTHONDONTWRITEBYTECODE=1 ml/.venv/bin/python \
  -m unittest ml.tools.test_jersey_candidate_integrity -v
```

Eight synthetic tests reproduced 19 failing assertions/subtests and two incidental
errors before the fix. Valid legacy/zero labels, roster filtering, empty rows,
and below-cutoff controls retain their previous behavior. All pass afterward.
No OCR, model inference, training, real footage, or network calls were used.
Abstaining on an exact tie is a consistency guarantee, not measured player-ID
accuracy or calibrated confidence.
