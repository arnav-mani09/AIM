const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");

const filename = path.join(__dirname, "../app/dashboard/page.tsx");
const source = ts.createSourceFile(filename, fs.readFileSync(filename, "utf8"), ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
let handler;
function visit(node) {
  if (ts.isVariableDeclaration(node) && node.name.getText(source) === "handleDeleteClip") handler = node.initializer;
  ts.forEachChild(node, visit);
}
visit(source);
assert.ok(handler);
const output = ts.transpileModule(`globalThis.subject = ${handler.getText(source)};`, {
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS },
}).outputText;
function deferred() {
  let resolve, reject;
  const promise = new Promise((success, failure) => { resolve = success; reject = failure; });
  return { promise, resolve, reject };
}
function mount() {
  let scope = { token: "token-A", teamId: 3 };
  const activeDataScope = { current: scope };
  const clipDeleteOwners = { current: new Map() };
  const state = { clips: [{ id: 12 }, { id: 13 }], refresh: 0, alerts: [] };
  const writes = [], reads = [];
  const invoke = () => {
    const context = {
      Error, authToken: scope.token, filmTeamId: scope.teamId, dataScope: scope, activeDataScope, clipDeleteOwners,
      filmRequestVersion: { current: 0 },
      deleteClip(...args) { const request = deferred(); writes.push({ args, ...request }); return request.promise; },
      fetchTeamClips(...args) { const request = deferred(); reads.push({ args, ...request }); return request.promise; },
      setClipList(update) { state.clips = update(state.clips); },
      setFilmRefreshTick(update) { state.refresh = update(state.refresh); },
      alert(message) { state.alerts.push(message); },
    };
    vm.runInNewContext(output, context, { filename });
    return context.subject;
  };
  return {
    state, writes, reads,
    remove(id = 12) { return invoke()(id); },
    navigate() { scope = { token: "token-B", teamId: 4 }; activeDataScope.current = scope; state.clips = [{ id: 12 }, { id: 99 }]; },
  };
}
const flush = async () => { for (let count = 0; count < 8; count += 1) await Promise.resolve(); };
(async () => {
  for (const [label, remaining, refreshError, expectedRemoved] of [
    ["lost success", [{ id: 13 }], false, true],
    ["already absent 404", [], false, true],
    ["still present", [{ id: 12 }, { id: 13 }], false, false],
    ["unconfirmed refresh", [], true, false],
  ]) {
    const harness = mount();
    const pending = harness.remove();
    await harness.remove();
    assert.equal(harness.writes.length, 1, label);
    harness.writes[0].reject(new Error(label));
    await flush();
    assert.equal(harness.reads.length, 1);
    if (refreshError) harness.reads[0].reject(new Error("Read unavailable"));
    else harness.reads[0].resolve(remaining);
    await pending;
    assert.equal(harness.state.clips.some((clip) => clip.id === 12), !expectedRemoved, label);
    assert.equal(harness.state.clips.some((clip) => clip.id === 13), true, "unrelated rows preserved");
    assert.equal(harness.state.alerts.length, expectedRemoved ? 0 : 1);
    assert.equal(harness.writes.length, 1, "no automatic DELETE replay");
    const retry = harness.remove();
    assert.equal(harness.writes.length, 2, "lock released");
    harness.writes[1].resolve();
    await retry;
  }
  const harness = mount();
  const old = harness.remove();
  harness.navigate();
  const current = harness.remove();
  harness.writes[0].reject(new Error("Old scope failure"));
  await old;
  assert.equal(harness.reads.length, 0, "stale failure cannot read new scope");
  await harness.remove();
  assert.equal(harness.writes.length, 2, "old cleanup cannot unlock current owner");
  assert.equal(harness.state.alerts.length, 0);
  harness.writes[1].resolve();
  await current;
  assert.equal(harness.state.clips[0].id, 99);
  console.log("Clip deletion recovery: lost success, confirmed absence, retained rows, failed refresh, scoped locks and no replay passed");
})().catch((error) => { console.error(error); process.exitCode = 1; });
