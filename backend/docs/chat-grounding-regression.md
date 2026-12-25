# Chat grounding boundary

Selected uploads are validated against the requesting team before client creation
or daily quota consumption. Missing and foreign uploads receive the same 422
response with an instruction to select an available game. Service callers receive
the same validation without relying on the route.

Clickable citations must reference shot IDs returned by `list_shots` during the
current question. Conversation history and aggregate box scores are not citation
evidence. At response time, cited events must still be live shots on a ready
upload belonging to the team, with finite, nonnegative film seconds. At most eight
distinct citations survive; other markers are removed. Explicit cross-game
questions remain supported: evidence from another game on the same team is valid
when fetched in the current question. Times are upload offsets, not game clocks.

`cd backend && .venv/bin/python -m unittest tests.test_chat -v` runs synthetic
SQLite/fake-model regression tests. Each case runs in a fresh subprocess with a
synthetic environment, dotenv disabled, and network connections and DNS denied
before application imports. Discovery only reads case names from the source AST;
it does not initialize application settings, database bindings, or route modules
in the parent process. The composed worker suite uses the same isolation.
`tests.test_chat_import_isolation` checks both fresh collection and preservation
of already-initialized settings, engine, and session-factory identities. No live
model is needed. Process startup makes these cases slower than in-process tests.

This boundary does not verify natural-language claims, force the model to use the
selected game in every tool call, or certify extraction completeness or model
accuracy. Removing an unsupported marker does not validate the surrounding text.
