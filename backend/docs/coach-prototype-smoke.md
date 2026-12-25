# Offline composed coach API smoke

`tests/test_coach_prototype_workflow.py` composes the actual auth, teams,
players, games, film, and clips FastAPI routers. Only the request database
dependency is overridden, using an in-memory SQLite StaticPool. The background
processing session factory points to that same database; auth/JWT/password
hashing, membership dependencies, and FilmProcessingService remain real.

## Run without private configuration or network

From the repository root, with the existing backend virtualenv installed:

```sh
cd backend
env -i PATH="$PATH" HOME=/nonexistent PYTHONDONTWRITEBYTECODE=1 \
  DATABASE_URL=sqlite:// SECRET_KEY=offline-smoke-only-not-a-real-secret \
  SENTRY_DSN='' AWS_EC2_METADATA_DISABLED=true DETECTION_ENABLED=false \
  .venv/bin/python - <<'PY'
import socket
import unittest
from unittest.mock import patch
from pydantic_settings.sources import DotEnvSettingsSource

def denied(*args, **kwargs):
    raise AssertionError("Offline smoke: network forbidden")

with patch.object(DotEnvSettingsSource, "_read_env_files", return_value={}), \
     patch.object(socket.socket, "connect", denied), \
     patch.object(socket.socket, "connect_ex", denied), \
     patch.object(socket, "create_connection", denied), \
     patch.object(socket.socket, "sendto", denied), \
     patch.object(socket, "getaddrinfo", denied):
    suite = unittest.defaultTestLoader.discover("tests", pattern="test_coach_prototype_workflow.py")
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(not result.wasSuccessful())
PY
```

The dotenv source and socket guard are patched **before importing application
code**. The empty environment and nonexistent HOME prevent inherited service
credentials and user configuration from being used. No configuration files are
created. Run this targeted module, not whole-suite discovery: unrelated tests
have their own environment and fixture assumptions.

## Coverage and boundaries

- Register three accounts, capture mocked verification email tokens, verify
  once, and log in through real password verification and JWT issuance.
- Create a coach team, roster player, single-use member invite, and game;
  check unauthenticated, invalid-token, outsider, and member roster-write denial.
- Log a made shot and read its chart as a member. Reject null-label and
  zone-clearing corrections without changing the chart; correct the make to a
  miss and verify the chart updates without dropping the attempt.
- Explicitly associate a differently titled film with the game. Replay the
  client request ID without creating another multipart upload; reject conflicting
  replay. Sign two parts and reconcile their synthetic storage manifest.
- Complete twice, asserting one storage completion and one worker spawn. Run
  the actual background entry point and processing service against fake Modal
  transport. Poll a valid synthetic proxy result into ready state, including
  fallback suggested segments, duration, and proxy-backed playback signing.
- Create a coach-selected segment, publish a source-range clip, and allow member
  reads/playback. Deny outsiders and reject cross-team resource IDs even when
  the requester belongs to the team named in the URL; denied reads never sign.

Storage multipart/presigning and Modal dispatch/results are mocked. No bytes
are uploaded or decoded, no signed URL is fetched, and no email is delivered.
This is not browser validation, a live worker/deployment check, video playback
validation, model/segmentation accuracy evaluation, PostgreSQL concurrency
coverage, or an exhaustive authorization suite. SQLite runs sequentially;
dispatch-once assertions cover replay, not concurrent completion races.
Possession corrections reject explicit null labels and changes that leave a
shot without a zone. Unrelated edits retain legacy missing zones/unknown point
values; removing a shot classification and its zone together remains supported.
Verification is exercised, but the test does not claim unverified login is
blocked (the current login router does not enforce that policy).
