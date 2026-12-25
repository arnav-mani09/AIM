# Email application-log privacy

When email delivery is unconfigured, `EmailService` prints only that delivery is
not configured and the message was not sent. It no longer prints recipients,
HTML bodies, verification links or password-reset links. Local development
should use a separately configured test mailbox or the offline API smoke's
mocked email transport; account links are not a supported console output.

Configured-provider failures print a fixed delivery-failure message and the
exception class, not the recipient or provider exception text. Exceptions still
propagate to callers, and successful delivery sends the same subject/body to the
configured recipient. This change does not acknowledge successful delivery when
email is unconfigured, add delivery retries, rotate tokens or alter registration
and verification semantics. A registration response alone does not prove email
was sent; real email remains a pilot acceptance gate.

The guarantee here covers application-written email stdout. It is not a blanket
audit of framework/provider logs, exception reporting, access logs or operator
tooling; those must also avoid sensitive account information. Old logs are not
retroactively deleted by this source change.

`tests.test_email_logging` uses synthetic addresses/tokens, mocked provider calls
and blocked network connections. Five cases cover both unconfigured message
types, successful transport, provider error details, and transport failures.

```sh
cd backend
.venv/bin/python -m unittest tests.test_email_logging tests.test_auth_sessions tests.test_coach_prototype_workflow
```
