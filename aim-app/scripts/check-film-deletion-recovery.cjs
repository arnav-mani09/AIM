const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");

const filename = path.join(__dirname, "../app/dashboard/page.tsx");
const source = ts.createSourceFile(filename, fs.readFileSync(filename, "utf8"), ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
let handler;
function visit(node) {
  if (ts.isVariableDeclaration(node) && node.name.getText(source) === "handleDeleteUpload") handler = node.initializer;
  ts.forEachChild(node, visit);
}
visit(source);
assert.ok(handler);
const output = ts.transpileModule(`globalThis.subject = ${handler.getText(source)};`, {
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS },
}).outputText;
class TeamApiError extends Error {
  constructor(message, status) { super(message); this.status = status; }
}
function deferred() {
  let resolve, reject;
  const promise = new Promise((success, failure) => { resolve = success; reject = failure; });
  return { promise, resolve, reject };
}
function mount() {
  let scope = { token: "token-A", teamId: 3 };
  const activeDataScope = { current: scope };
  const filmDeleteOwners = { current: new Map() };
  const filmRequestVersion = { current: 0 };
  const state = { films: [{ id: 12 }, { id: 13 }], refresh: 0, confirms: 0, confirmed: true };
  const writes = [], reads = [];
  return {
    state, writes, reads, filmRequestVersion,
    remove(id = 12) {
      const context = {
        Error, TeamApiError, authToken: scope.token, filmTeamId: scope.teamId, dataScope: scope,
        activeDataScope, filmDeleteOwners, filmRequestVersion,
        window: { confirm(message) { assert.equal(message, "Remove this film from the library?"); state.confirms += 1; return state.confirmed; } },
        deleteGameFilm(...args) { const request = deferred(); writes.push({ args, ...request }); return request.promise; },
        fetchGameUpload(...args) { const request = deferred(); reads.push({ args, ...request }); return request.promise; },
        setFilmList(update) { state.films = update(state.films); },
        setFilmRefreshTick(update) { state.refresh = update(state.refresh); },
      };
      vm.runInNewContext(output, context, { filename });
      return context.subject(id);
    },
    navigate(token = "token-B", teamId = 4) {
      scope = { token, teamId }; activeDataScope.current = scope;
      state.films = [{ id: 12 }, { id: 99 }];
    },
    unmount() { activeDataScope.current = null; },
  };
}
const flush = async () => { for (let count = 0; count < 8; count += 1) await Promise.resolve(); };
(async () => {
  for (const outcome of ["success", "absent", "present", 401, 403, 500, "network", "timeout", "untyped404"]) {
    const harness = mount();
    const pending = harness.remove();
    const result = pending.then(() => null, (error) => error);
    await harness.remove();
    assert.equal(harness.state.confirms, 1, "duplicate suppressed before confirmation");
    assert.deepEqual(harness.writes[0].args, ["token-A", 3, 12]);
    if (outcome === "success") harness.writes[0].resolve();
    else {
      harness.writes[0].reject(new TeamApiError("Original deletion failure", 404));
      await flush();
      assert.equal(harness.reads.length, 1);
      assert.deepEqual(harness.reads[0].args, ["token-A", 3, 12]);
      await harness.remove();
      assert.equal(harness.writes.length, 1, "lock covers reconciliation");
      if (outcome === "present") harness.reads[0].resolve({ id: 12 });
      else if (outcome === "absent") harness.reads[0].reject(new TeamApiError("Not found", 404));
      else if (typeof outcome === "number") harness.reads[0].reject(new TeamApiError("Read denied", outcome));
      else harness.reads[0].reject(Object.assign(new Error(outcome), outcome === "untyped404" ? { status: 404 } : {}));
    }
    const error = await result;
    const removed = outcome === "success" || outcome === "absent";
    assert.equal(harness.state.films.some((film) => film.id === 12), !removed, String(outcome));
    assert.equal(harness.state.films.some((film) => film.id === 13), true);
    assert.equal(harness.state.refresh, removed ? 1 : 0);
    assert.equal(harness.filmRequestVersion.current, removed ? 1 : 0);
    if (!removed) assert.match(error.message, outcome === "present" ? /Original deletion failure/ : /could not be confirmed.*Refresh/);
    else assert.equal(error, null);
    assert.equal(harness.writes.length, 1, "no automatic DELETE replay");
    const retry = harness.remove();
    assert.equal(harness.writes.length, 2, "deliberate retry unlocked");
    harness.writes[1].resolve(); await retry;
  }
  const cancelled = mount();
  cancelled.state.confirmed = false; await cancelled.remove();
  assert.equal(cancelled.writes.length, 0); assert.equal(cancelled.reads.length, 0);
  cancelled.state.confirmed = true;
  const first = cancelled.remove(); const second = cancelled.remove(13);
  assert.equal(cancelled.writes.length, 2, "different uploads remain independent");
  cancelled.writes.forEach((request) => request.resolve()); await Promise.all([first, second]);
  for (const navigation of ["team", "account", "unmount"]) {
    for (const phase of ["delete-success", "delete-failure", "read-404", "read-failure", "read-present"]) {
      const harness = mount(); const old = harness.remove();
      if (phase.startsWith("read")) { harness.writes[0].reject(new Error("Lost response")); await flush(); }
      if (navigation === "unmount") harness.unmount();
      else harness.navigate(navigation === "team" ? "token-A" : "token-B", navigation === "team" ? 4 : 3);
      const current = navigation === "unmount" ? null : harness.remove();
      if (phase === "delete-success") harness.writes[0].resolve();
      else if (phase === "delete-failure") harness.writes[0].reject(new Error("Stale failure"));
      else if (phase === "read-present") harness.reads[0].resolve({ id: 12 });
      else harness.reads[0].reject(new TeamApiError("Stale read", phase === "read-404" ? 404 : 500));
      await old;
      assert.equal(harness.state.refresh, 0, "stale completion cannot refresh");
      assert.equal(harness.filmRequestVersion.current, 0);
      assert.equal(harness.state.films[0].id, 12, "stale completion cannot remove");
      assert.equal(harness.reads.length, phase.startsWith("read") ? 1 : 0);
      if (current) {
        await harness.remove(); assert.equal(harness.writes.length, 2, "old cleanup preserves new owner");
        harness.writes[1].resolve(); await current;
        assert.equal(harness.state.films[0].id, 99);
      }
    }
  }
  console.log("Film deletion recovery: actual-source confirmation, single scoped GET, typed 404, retained errors, scoped locks, stale completions and no replay passed");
})().catch((error) => { console.error(error); process.exitCode = 1; });
