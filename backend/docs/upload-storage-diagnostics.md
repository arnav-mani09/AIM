# Safe upload storage diagnostics

The film route's `_storage_error` helper reports the fixed operation
`Storage operation failed` and the exception class to stdout and an explicit
Sentry message at error level. It does not format the exception or explicitly
send the original exception object to Sentry. Provider messages can contain
signed URLs, tokens, filesystem paths, or configuration values.

The HTTP contract remains 502 with detail
`Film storage is unavailable, try again`. The helper does not persist errors or
change upload state. Completion-failure regressions verify that the upload stays
retryable, with no processing dispatch or private markers in stored state,
responses, stdout, or explicit telemetry arguments. Synthetic configuration,
signed URL, token, and path markers cover storage configuration, SDK base, and
provider client exceptions.

Callers still use `raise _storage_error(exc) from exc`. The original cause and
traceback are intentionally unchanged: this helper-only change does not claim
to sanitize caller exception chains, automatic Sentry capture, SDK context,
breadcrumbs, or other handlers. No broad Sentry redaction guarantee is made.
The generic storage operation label is fixed because this helper receives no
caller operation; provider operation names and exception messages are not used.

Run the offline regressions with:

```sh
cd backend
.venv/bin/python -m unittest tests.test_film_storage_diagnostics -q
```

Tests use in-memory SQLite, mocked storage and telemetry, and a network guard.
No live storage, secrets, configuration inspection, or remote calls are needed.
