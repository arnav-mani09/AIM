const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");

const filename = path.resolve(__dirname, "../app/dashboard/page.tsx");
const source = fs.readFileSync(process.argv[2] || filename, "utf8");
const parsed = ts.createSourceFile(filename, source, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
let effect, dependencies;
function visit(node) {
  if (ts.isCallExpression(node) && node.expression.getText(parsed) === "useEffect"
      && node.arguments[0]?.getText(parsed).includes("fetchTeams(")) {
    effect = node.arguments[0];
    dependencies = node.arguments[1].getText(parsed);
  }
  ts.forEachChild(node, visit);
}
visit(parsed);
assert.ok(effect);
const output = ts.transpileModule(`globalThis.subject = ${effect.getText(parsed)};`, {
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS },
}).outputText;
function deferred() {
  let resolve, reject;
  const promise = new Promise((success, failure) => { resolve = success; reject = failure; });
  return { promise, resolve, reject };
}
function mount() {
  const state = { Teams: [], FilmTeamId: "", TeamsLoading: true, TeamsError: null };
  const requests = [];
  const context = {
    Error, JSON, Number, authToken: "synthetic-token", filmTeamId: "",
    window: { localStorage: { getItem: () => "synthetic-token" } },
    atob: () => '{"sub":"1"}', router: { push() { throw new Error("Unexpected redirect"); } },
    fetchTeams() { const pending = deferred(); requests.push(pending); return pending.promise; },
  };
  for (const name of ["Teams", "TeamsError", "TeamsLoading", "FilmTeamId", "AuthToken", "CurrentUserId"]) {
    context[`set${name}`] = (value) => { state[name] = typeof value === "function" ? value(state[name]) : value; };
  }
  vm.runInNewContext(output, context, { filename });
  return { state, requests, context, run: () => context.subject() };
}
const settle = async () => { for (let turn = 0; turn < 8; turn++) await Promise.resolve(); };
(async () => {
  const selected = mount();
  selected.run();
  selected.state.FilmTeamId = 7;
  selected.requests[0].resolve([{ id: 1, team: { id: 1 } }]);
  await settle();
  assert.equal(selected.state.FilmTeamId, 7, "A late initial list must not reset the coach's chosen team");

  const stale = mount();
  const cleanup = stale.run();
  assert.equal(typeof cleanup, "function");
  cleanup();
  stale.run();
  stale.requests[1].resolve([{ id: 2, team: { id: 2 } }]);
  await settle();
  stale.requests[0].resolve([{ id: 1, team: { id: 1 } }]);
  await settle();
  assert.equal(stale.state.Teams[0].id, 2, "A refreshed list must survive an older snapshot");

  const failed = mount();
  const cancel = failed.run();
  cancel();
  failed.run();
  failed.requests[1].resolve([{ id: 2, team: { id: 2 } }]);
  await settle();
  failed.requests[0].reject(new Error("Stale failure"));
  await settle();
  assert.equal(failed.state.TeamsError, null);

  const unmounted = mount();
  unmounted.run()();
  const before = JSON.stringify(unmounted.state);
  unmounted.requests[0].resolve([{ id: 1, team: { id: 1 } }]);
  await settle();
  assert.equal(JSON.stringify(unmounted.state), before);

  const initial = mount();
  initial.run();
  initial.requests[0].resolve([{ id: 3, team: { id: 3 } }]);
  await settle();
  assert.equal(initial.state.FilmTeamId, 3);
  assert.equal(initial.state.TeamsLoading, false);
  assert.ok(dependencies.includes("teamsRefreshRevision"));
  assert.ok(!dependencies.includes("filmTeamId"));
  console.log("Team loading: 6 actual-source scope and refresh checks passed");
})().catch((error) => { console.error(error); process.exitCode = 1; });
