const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");

const filename = path.resolve(__dirname, "../components/RosterPanel.tsx");
const source = fs.readFileSync(filename, "utf8");
const parsed = ts.createSourceFile(filename, source, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
const component = parsed.statements.find((node) => ts.isFunctionDeclaration(node) && node.name.text === "TeamRosterPanel");
const returned = component.body.statements.find(ts.isReturnStatement);
const executable = source.slice(component.getStart(parsed), returned.getStart(parsed)) +
  "return { players, loading, saveError, notice, editingId, name, jersey, saving, savePlayer, editPlayer, resetForm, setName, setJersey }; }";
const output = ts.transpileModule(executable, { compilerOptions: { target: ts.ScriptTarget.ES2020 } }).outputText;
const flush = async () => { for (let turn = 0; turn < 12; turn++) await Promise.resolve(); };
const deferred = () => {
  let resolve, reject;
  const promise = new Promise((yes, no) => { resolve = yes; reject = no; });
  return { promise, resolve, reject };
};

function mount() {
  const hooks = [], effects = [], requests = [], timers = new Map();
  let cursor = 0, nextTimer = 0, writes = 0;
  const context = {
    Error, Promise,
    setTimeout(callback, delay) { assert.equal(delay, 30_000); timers.set(++nextTimer, callback); return nextTimer; },
    clearTimeout(timer) { timers.delete(timer); },
    useState(initial) {
      const index = cursor++;
      if (!(index in hooks)) hooks[index] = initial;
      return [hooks[index], (value) => { writes++; hooks[index] = typeof value === "function" ? value(hooks[index]) : value; }];
    },
    useRef(initial) { const index = cursor++; return hooks[index] ??= { current: initial }; },
    useEffect(callback, deps) {
      const index = cursor++;
      if (!hooks[index] || deps.some((value, position) => value !== hooks[index].deps[position])) {
        hooks[index]?.cleanup?.();
        hooks[index] = { deps };
        effects.push(() => { hooks[index].cleanup = callback(); });
      }
    },
  };
  for (const method of ["fetchPlayers", "createPlayer", "updatePlayer"]) context[method] = (...args) => {
    const pending = { method, args, ...deferred() };
    requests.push(pending);
    return pending.promise;
  };
  vm.runInNewContext(output, context, { filename });
  const harness = {
    requests, timers,
    render() {
      cursor = 0;
      harness.view = context.TeamRosterPanel({ token: "synthetic", teamId: 7, canEdit: true });
      while (effects.length) effects.shift()();
      return harness.view;
    },
    submit() { return harness.view.savePlayer({ preventDefault() {} }); },
    unmount() { for (const hook of hooks) hook?.cleanup?.(); return writes; },
    get writes() { return writes; },
  };
  harness.render();
  return harness;
}

const existing = { id: 9, name: "Old name", jersey_number: "12" };
const saved = { id: 9, name: "New name", jersey_number: "12" };
async function ready(edit) {
  const harness = mount();
  harness.requests[0].resolve(edit ? [existing] : []);
  await flush();
  harness.render();
  if (edit) harness.view.editPlayer(existing);
  harness.view.setName("New name");
  harness.view.setJersey("12");
  harness.render();
  return harness;
}

(async () => {
  for (const edit of [false, true]) {
    for (const outcome of ["match", "unchanged", "mismatch", "wrong-id", "failure", "timeout"]) {
      const harness = await ready(edit);
      const pending = harness.submit();
      await harness.submit();
      assert.equal(harness.requests.length, 2, "same-turn submissions are locked");
      assert.equal(harness.requests[1].method, edit ? "updatePlayer" : "createPlayer");
      harness.requests[1].reject(Object.assign(new Error("Response body stalled after commit"), { ambiguous: true }));
      await flush();
      assert.equal(harness.requests.length, 3);
      assert.equal(harness.requests[2].method, "fetchPlayers");
      harness.render();
      assert.equal(harness.view.saving, true);
      harness.view.editPlayer(existing);
      assert.equal(harness.render().name, "New name");
      if (outcome === "failure") harness.requests[2].reject(new Error("Read failed"));
      else if (outcome === "timeout") [...harness.timers.values()][0]();
      else harness.requests[2].resolve(outcome === "match" ? [saved] : outcome === "unchanged" ? (edit ? [existing] : []) :
        outcome === "wrong-id" ? [{ ...saved, id: 99 }] : [{ ...saved, name: "Someone else" }]);
      await pending;
      const view = harness.render();
      const confirmed = outcome === "match" || (!edit && outcome === "wrong-id");
      assert.equal(view.saving, false);
      assert.equal(view.name, confirmed ? "" : "New name");
      assert.equal(view.jersey, confirmed ? "" : "12");
      assert.equal(view.editingId, confirmed || !edit ? null : 9);
      assert.equal(Boolean(view.notice), confirmed);
      if (!confirmed) assert.match(view.saveError, /draft is retained/);
      assert.equal(harness.timers.size, 0);
      assert.equal(harness.requests.filter((request) => request.method !== "fetchPlayers").length, 1, "never replay mutations");
      if (outcome === "mismatch" && !edit) {
        await harness.submit();
        assert.equal(harness.requests.length, 3, "reconciled jersey blocks duplicate create");
      }
      if (outcome === "timeout") {
        harness.requests[2].resolve([saved]);
        await flush();
        assert.equal(harness.render().name, "New name", "late refresh cannot erase draft");
      }
      view.resetForm();
      assert.equal(harness.render().editingId, null, "cancel remains available");
      harness.view.editPlayer(existing);
      assert.equal(harness.render().editingId, 9, "edit lock releases");
      harness.unmount();
    }
  }
  for (const stage of ["mutation", "refresh"]) {
    const harness = await ready(false);
    const pending = harness.submit();
    if (stage === "refresh") {
      harness.requests[1].reject(new Error("Response lost"));
      await flush();
    }
    const writes = harness.unmount();
    if (stage === "mutation") harness.requests[1].reject(new Error("Late failure"));
    await pending;
    if (stage === "refresh") harness.requests[2].resolve([saved]);
    await flush();
    assert.equal(harness.writes, writes, "old token/team scope cannot update state");
    assert.equal(harness.timers.size, 0);
  }
  const harness = await ready(false);
  const pending = harness.submit();
  harness.requests[1].reject(Object.assign(new Error("Invalid player"), { status: 422, ambiguous: false }));
  await pending;
  assert.equal(harness.render().saving, false);
  assert.equal(harness.view.name, "New name");
  assert.equal(harness.requests.length, 2, "definite rejection needs no refresh");
  assert.match(source, /key=\{`\$\{props.teamId\}:\$\{props.token\}`\}/);
  harness.unmount();
  console.log("Roster recovery: actual-source create/edit reconciliation, draft, lock, timeout, and scope checks passed");
})().catch((error) => { console.error(error); process.exitCode = 1; });
