# Session validation and inactive accounts

The login endpoint issues the existing configured JWT format and lifetime.
Protected endpoints continue to use the configured signing algorithm and key
through the established JWT library; no signing or password algorithm changes
are introduced.

Session validation now requires an expiration claim. Expired sessions, missing
or unreadable expiration, invalid signatures, disallowed signing algorithms,
and malformed tokens receive the existing generic HTTP 403 credentials error.
User subjects must be canonical positive ASCII decimal IDs within the
PostgreSQL signed integer range. Missing or invalid subjects return HTTP 401
without a user-table query. Noncanonical spellings such as whitespace, a plus
sign, leading zeroes or Unicode digits are not issued by normal login and are
no longer accepted. A valid subject for a deleted account retains HTTP 404.

Inactive accounts cannot log in; login uses the same generic HTTP 400 response
as incorrect credentials and issues no token. Previously issued sessions are
also denied with HTTP 403 when their account is inactive. This honors existing
`User.is_active`; it does not add account-administration endpoints or change
any live accounts. Normal request-scoped database sessions check account state
on each authenticated request; already-running work is not revoked by this
check. Email verification policy is unchanged: active unverified accounts can
still log in.

## Offline tests

`tests.test_auth_sessions` uses synthetic keys, local SQLite state, actual
JWT issuance/validation, password verification and FastAPI dependencies, with
network calls blocked. It covers normal login, subject type/range boundaries,
expiration errors, configured algorithm/key behavior, deleted accounts and
deactivation after issuance. Rejected sessions do not attach an authenticated
Sentry user. It is not a live deployment, email or external identity-provider
interoperability check.

```sh
cd backend
.venv/bin/python -m unittest tests.test_auth_sessions tests.test_coach_prototype_workflow
```
