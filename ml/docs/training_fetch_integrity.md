# Preserve local training artifacts across failed downloads

## Demonstrated failure

The training launcher's `fetch` opened existing local artifacts with `wb` before
reading remote chunks. A failed checkpoint stream replaced valid previous weights
with partial bytes. A later failure downloading the summary left a mixed local run
with some new artifacts and some old ones. Invalid summary JSON or missing
`best_ap` was discovered only after all previous artifacts had been overwritten.

Four new synthetic test methods cover interrupted checkpoint streams, late remote
failures, invalid/missing summary fields, and successful chunked downloads. Before
the fix, three regression methods produce four failing assertions (including two
summary subtests); the successful-download control passes.

## Fix

Download all four expected files into a temporary sibling directory, close their
streams, and parse the summary's existing `best_ap` field before replacing any
destination file. Successful downloads use same-filesystem `Path.replace` for each
artifact. Temporary downloads are cleaned up on success and ordinary exceptions.
Existing run names, artifact names, remote read paths, and successful CLI output
remain unchanged. No Torch deserialization or new dependency is introduced.

## Validation

The training-contract suite passes 46 tests in both existing Python environments:

```sh
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=ml/tools \
  ml/.venv/bin/python -m unittest test_training_contract -v
```

Use `python3` in place of `ml/.venv/bin/python` for the second environment. Tests
write only temporary synthetic files and mock the Modal volume. No remote fetch,
training, inference, real checkpoint mutation, or paid operation is performed.

## Limits

This is download-failure isolation, not an atomic four-file transaction. Filesystem
errors or process termination during the replacement loop may still leave mixed
versions. Concurrent fetches are not serialized. Hard termination can leave a
temporary directory; no persistent cleanup service is added. An unsuccessful first
fetch may leave an empty run directory. No remote checksum, checkpoint authenticity,
semantic prediction validation, or newly strengthened metric contract is claimed.
The existing summary schema is checked only as needed by the existing CLI reader.
