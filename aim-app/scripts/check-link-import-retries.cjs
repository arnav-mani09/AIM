const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");

const filename = path.resolve(__dirname, "../app/dashboard/page.tsx");
const source = fs.readFileSync(process.argv[2] || filename, "utf8");
const parsed = ts.createSourceFile(filename, source, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
let handler;
let scopeEffect;
function visit(node) {
  if (ts.isVariableDeclaration(node) && node.name.getText(parsed) === "handleFilmUpload") handler = node.initializer;
  if (ts.isCallExpression(node) && node.expression.getText(parsed) === "useLayoutEffect"
      && node.arguments[0]?.getText(parsed).includes("activeDataScope.current = dataScope")) scopeEffect = node.arguments[0];
  ts.forEachChild(node, visit);
}
visit(parsed);
assert.ok(handler, "Actual dashboard upload handler must exist");
assert.ok(scopeEffect, "Scope invalidation must execute at commit, before passive effects");
const scopeOutput = ts.transpileModule(`globalThis.commitScope = ${scopeEffect.getText(parsed)};`, {
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS },
}).outputText;
const output = ts.transpileModule(`globalThis.subject = ${handler.getText(parsed)};`, {
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS },
}).outputText;
class TeamApiError extends Error {
  constructor(message, status) { super(message); this.status = status; }
}
function deferred() {
  let resolve;
  let reject;
  const promise = new Promise((success, failure) => { resolve = success; reject = failure; });
  return { promise, resolve, reject };
}
const response = (status = "importing") => ({ id: 7, title: "Game", status, processing_error: null });

function mount() {
  let scope = { token: "token-A", teamId: 1 };
  const activeDataScope = { current: scope };
  const filmSubmitLock = { current: false };
  const filmImportOwner = { current: null };
  const filmImportIntents = { current: new Map() };
  const filmRequestVersion = { current: 7 };
  const state = { filmList: [], filmListTeamId: 1, filmListToken: "token-A", filmStatus: "idle", filmFeedback: "", refresh: 0 };
  const calls = [];
  let generated = 0;
  let uuidAvailable = true;
  let uuidThrows = false;
  const form = {
    isConnected: true, resets: 0,
    values: { title: "Game", source_url: "https://cdn.example/film.mp4?test=synthetic", notes: "", valley_jersey: "white", opponent_jersey: "navy" },
    reset() { this.resets += 1; },
  };
  const setter = (name) => (value) => { state[name] = typeof value === "function" ? value(state[name]) : value; };
  const renderHandler = () => {
    const context = {
      Error, TypeError, TeamApiError,
      authToken: scope.token, filmTeamId: scope.teamId, teams: [], pendingFilm: null,
      filmSubmitLock, filmImportOwner, filmImportIntents, activeDataScope, filmRequestVersion, dataScope: scope,
      filmListTeamId: state.filmListTeamId, uploadMethod: "link", linkImportEnabled: true,
      validateFilmLink: () => null,
      selectedGameId: () => null, filmGameValue: "", filmGames: [],
      FormData: class { constructor(current) { this.current = current; } get(name) { return this.current.values[name] ?? null; } },
      crypto: { randomUUID: uuidAvailable ? () => {
        if (uuidThrows) throw new Error("Synthetic UUID generation failure");
        return `00000000-0000-4000-8000-${String(++generated).padStart(12, "0")}`;
      } : undefined },
      setFilmList: setter("filmList"), setFilmListTeamId: setter("filmListTeamId"), setFilmListToken: setter("filmListToken"),
      setFilmStatus: setter("filmStatus"), setFilmFeedback: setter("filmFeedback"), setFilmRefreshTick: setter("refresh"),
      importGameFilm(token, team, payload) {
        const pending = deferred();
        calls.push({ token, team, payload: JSON.parse(JSON.stringify(payload)), ...pending });
        return pending.promise;
      },
      fetch() { throw new Error("Network forbidden"); },
    };
    vm.runInNewContext(output, context, { filename });
    return context.subject;
  };
  const commitScope = () => {
    const context = { activeDataScope, dataScope: scope, filmImportOwner, filmSubmitLock,
      setFilmStatus: setter("filmStatus"), setFilmFeedback: setter("filmFeedback") };
    vm.runInNewContext(scopeOutput, context, { filename });
    context.commitScope();
  };
  return {
    state, calls, form, filmRequestVersion, filmSubmitLock,
    capture() { return renderHandler(); },
    submit() { return renderHandler()({ preventDefault() {}, currentTarget: form }); },
    navigate(teamId, token = "token-A") {
      scope = { token, teamId };
      commitScope();
      Object.assign(state, { filmList: [{ id: 99, title: "New scope film" }], filmListTeamId: teamId,
        filmListToken: token, filmFeedback: "New scope draft" });
    },
    unmount() { activeDataScope.current = null; },
    disableUUID() { uuidAvailable = false; },
    throwUUID(value) { uuidThrows = value; },
  };
}

async function main() {
  let passed = 0;
  let failed = 0;
  async function check(name, run) {
    try { await run(mount()); passed += 1; console.log(`PASS ${name}`); }
    catch (error) { failed += 1; console.error(`FAIL ${name}: ${error.message}`); }
  }
  await check("ambiguous retries reuse a defined UUID", async (harness) => {
    let pending = harness.submit();
    const requestId = harness.calls[0].payload.client_request_id;
    harness.calls[0].reject(new TypeError("Synthetic response loss"));
    await pending;
    pending = harness.submit();
    harness.calls[1].resolve(response());
    await pending;
    assert.equal(typeof requestId, "string");
    assert.equal(harness.calls[1].payload.client_request_id, requestId);
  });
  await check("changed payload starts a different explicit intent", async (harness) => {
    let pending = harness.submit();
    harness.calls[0].reject(new TypeError("Synthetic response loss"));
    await pending;
    harness.form.values.title = "Different game";
    pending = harness.submit();
    harness.calls[1].resolve(response());
    await pending;
    assert.notEqual(harness.calls[0].payload.client_request_id, harness.calls[1].payload.client_request_id);
  });
  await check("acknowledged imports do not content-deduplicate later explicit submissions", async (harness) => {
    let pending = harness.submit();
    harness.calls[0].resolve(response());
    await pending;
    pending = harness.submit();
    harness.calls[1].resolve(response());
    await pending;
    assert.notEqual(harness.calls[0].payload.client_request_id, harness.calls[1].payload.client_request_id);
  });
  await check("same-render repeated submits dispatch once", async (harness) => {
    const first = harness.submit();
    const second = harness.submit();
    assert.equal(harness.calls.length, 1);
    harness.calls[0].resolve(response());
    await Promise.all([first, second]);
  });
  await check("team switch releases unresolved import loading before passive effects", async (harness) => {
    const old = harness.submit();
    assert.equal(harness.state.filmStatus, "loading");
    harness.navigate(2);
    assert.equal(harness.state.filmStatus, "idle");
    assert.equal(harness.filmSubmitLock.current, false);
    const current = harness.submit();
    assert.equal(harness.calls.length, 2);
    harness.calls[0].resolve(response());
    await old;
    assert.equal(harness.state.filmStatus, "loading");
    assert.equal(harness.filmSubmitLock.current, true);
    await harness.submit();
    assert.equal(harness.calls.length, 2);
    harness.calls[1].resolve(response());
    await current;
    assert.equal(harness.filmSubmitLock.current, false);
  });
  await check("account switch isolates old failures and current submission ownership", async (harness) => {
    const old = harness.submit();
    const requestId = harness.calls[0].payload.client_request_id;
    harness.navigate(1, "token-B");
    const current = harness.submit();
    harness.calls[0].reject(new TypeError("Old account response loss"));
    await old;
    assert.equal(harness.state.filmStatus, "loading");
    assert.equal(harness.filmSubmitLock.current, true);
    harness.calls[1].resolve(response());
    await current;
    harness.navigate(1);
    const retry = harness.submit();
    assert.equal(harness.calls[2].payload.client_request_id, requestId);
    harness.calls[2].resolve(response());
    await retry;
  });
  await check("scope change never releases a direct-upload lock", async (harness) => {
    harness.filmSubmitLock.current = true;
    harness.state.filmStatus = "loading";
    harness.navigate(2);
    assert.equal(harness.filmSubmitLock.current, true);
    assert.equal(harness.state.filmStatus, "loading");
    await harness.submit();
    assert.equal(harness.calls.length, 0);
  });
  await check("stale acknowledgement retains identity until active-scope reconciliation", async (harness) => {
    const old = harness.submit();
    const requestId = harness.calls[0].payload.client_request_id;
    harness.navigate(2);
    harness.calls[0].resolve(response());
    await old;
    harness.navigate(1);
    const retry = harness.submit();
    assert.equal(harness.calls[1].payload.client_request_id, requestId);
    harness.calls[1].resolve(response());
    await retry;
  });
  await check("late success cannot discard a same-intent replacement's ambiguous retry", async (harness) => {
    const old = harness.submit();
    const requestId = harness.calls[0].payload.client_request_id;
    harness.navigate(2);
    harness.navigate(1);
    const replacement = harness.submit();
    assert.equal(harness.calls[1].payload.client_request_id, requestId);
    harness.calls[0].resolve(response());
    await old;
    harness.calls[1].reject(new TypeError("Replacement response loss"));
    await replacement;
    const retry = harness.submit();
    assert.equal(harness.calls[2].payload.client_request_id, requestId);
    harness.calls[2].resolve(response());
    await retry;
  });
  await check("old render cannot submit after a scope commit", async (harness) => {
    const oldHandler = harness.capture();
    harness.navigate(2);
    await oldHandler({ preventDefault() {}, currentTarget: harness.form });
    assert.equal(harness.calls.length, 0);
    assert.equal(harness.state.filmFeedback, "New scope draft");
  });
  await check("unsupported UUID generation fails before locking or dispatch", async (harness) => {
    harness.disableUUID();
    await harness.submit();
    assert.equal(harness.calls.length, 0);
    assert.equal(harness.state.filmStatus, "error");
    assert.match(harness.state.filmFeedback, /secure connection/i);
    await harness.submit();
    assert.equal(harness.state.filmStatus, "error");
  });
  await check("throwing preparation releases controls and allows an explicit retry", async (harness) => {
    harness.throwUUID(true);
    await harness.submit();
    assert.equal(harness.calls.length, 0);
    assert.equal(harness.state.filmStatus, "error");
    assert.equal(harness.filmSubmitLock.current, false);
    assert.match(harness.state.filmFeedback, /UUID generation failure/);
    harness.throwUUID(false);
    const retry = harness.submit();
    assert.equal(harness.calls.length, 1);
    harness.calls[0].resolve(response());
    await retry;
    assert.equal(harness.state.filmStatus, "success");
  });
  await check("terminal error replay is not presented as queued", async (harness) => {
    const pending = harness.submit();
    harness.calls[0].resolve(response("error"));
    await pending;
    assert.equal(harness.state.filmStatus, "error");
    assert.doesNotMatch(harness.state.filmFeedback, /Import queued/);
    assert.equal(harness.form.resets, 0);
  });
  await check("ready replay is presented as ready", async (harness) => {
    const pending = harness.submit();
    harness.calls[0].resolve(response("ready"));
    await pending;
    assert.match(harness.state.filmFeedback, /ready/i);
    assert.doesNotMatch(harness.state.filmFeedback, /Import queued/);
  });
  await check("late import success cannot overwrite another team's draft or library", async (harness) => {
    const pending = harness.submit();
    harness.navigate(2);
    harness.calls[0].resolve(response());
    await pending;
    assert.equal(harness.state.filmList[0].id, 99);
    assert.equal(harness.state.filmFeedback, "New scope draft");
    assert.equal(harness.form.resets, 0);
  });
  await check("late errors cannot overwrite a new token scope", async (harness) => {
    const pending = harness.submit();
    harness.navigate(1, "token-B");
    harness.calls[0].reject(new Error("Old request error"));
    await pending;
    assert.equal(harness.state.filmFeedback, "New scope draft");
    assert.equal(harness.state.filmStatus, "idle");
  });
  await check("request identities stay isolated across teams", async (harness) => {
    let pending = harness.submit();
    harness.calls[0].reject(new TypeError("Synthetic response loss"));
    await pending;
    harness.navigate(2);
    pending = harness.submit();
    harness.calls[1].resolve(response());
    await pending;
    assert.notEqual(harness.calls[0].payload.client_request_id, harness.calls[1].payload.client_request_id);
    assert.equal(harness.calls[1].team, 2);
  });
  await check("confirmed conflicts allow an explicit fresh intent", async (harness) => {
    let pending = harness.submit();
    harness.calls[0].reject(new TeamApiError("Request was deleted", 409));
    await pending;
    pending = harness.submit();
    harness.calls[1].resolve(response());
    await pending;
    assert.notEqual(harness.calls[0].payload.client_request_id, harness.calls[1].payload.client_request_id);
  });
  await check("ambiguous service failures retain the original intent", async (harness) => {
    let pending = harness.submit();
    harness.calls[0].reject(new TeamApiError("Dispatch confirmation unavailable", 503));
    await pending;
    pending = harness.submit();
    harness.calls[1].resolve(response("processing"));
    await pending;
    assert.equal(harness.calls[0].payload.client_request_id, harness.calls[1].payload.client_request_id);
    assert.match(harness.state.filmFeedback, /preparing/i);
    assert.doesNotMatch(harness.state.filmFeedback, /Import queued/);
  });
  await check("returning to a prior scope retains an ambiguous intent", async (harness) => {
    let pending = harness.submit();
    harness.calls[0].reject(new TypeError("Synthetic response loss"));
    await pending;
    harness.navigate(2);
    pending = harness.submit();
    harness.calls[1].resolve(response());
    await pending;
    harness.navigate(1);
    pending = harness.submit();
    harness.calls[2].resolve(response());
    await pending;
    assert.equal(harness.calls[0].payload.client_request_id, harness.calls[2].payload.client_request_id);
  });
  await check("acknowledged import invalidates earlier library reads", async (harness) => {
    const pending = harness.submit();
    harness.calls[0].resolve(response());
    await pending;
    assert.equal(harness.filmRequestVersion.current, 8);
    assert.equal(harness.state.filmList[0].id, 7);
  });
  await check("settlement after unmount does not reset the form or publish feedback", async (harness) => {
    const pending = harness.submit();
    harness.unmount();
    harness.calls[0].resolve(response());
    await pending;
    assert.equal(harness.form.resets, 0);
    assert.equal(harness.state.filmStatus, "loading");
  });
  console.log(`${passed} passed; ${failed} failed`);
  process.exitCode = failed ? 1 : 0;
}

main().catch((error) => { console.error(error); process.exitCode = 1; });
