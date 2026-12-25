const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const ts = require("typescript");
const source = fs.readFileSync(require("node:path").join(__dirname, "../lib/reviewApi.ts"), "utf8");
function harness(fetch, development = false) {
  const subject = { exports: {} };
  const timers = new Map();
  const fakeCalls = [];
  let sequence = 0;
  vm.runInNewContext(ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS } }).outputText, {
    module: subject, exports: subject.exports, Error, AbortController, fetch,
    process: { env: { NODE_ENV: development ? "development" : "production" } },
    setTimeout(callback, delay) { assert.equal(delay, 30000); timers.set(++sequence, callback); return sequence; },
    clearTimeout(id) { timers.delete(id); },
    require() { return Object.fromEntries(["mockSwapTeams", "mockFetchEvents", "mockAddPlay", "mockAddShot", "mockPatchEvent"].map(name => [name, async () => {
      fakeCalls.push(name);
      return { status: "ready", events: [] };
    }])); },
  });
  return { api: subject.exports, timers, fakeCalls };
}
async function main() {
  const operations = [
    api => api.patchReviewEvent("token", 1, 2, 3, { made: true }),
    api => api.patchReviewPlay("token", 1, 2, 3, { team: "valley" }),
    api => api.addReviewShot("token", 1, 2, { t: 0, team: "valley", shot_type: "fg_unknown", made: false, client_request_id: "intent" }),
    api => api.addReviewPlay("token", 1, 2, { t: 0, team: "valley", type: "to", client_request_id: "intent" }),
    api => api.swapReviewTeams("token", 1, 2, "intent"),
    api => api.rerunReviewEvents("token", 1, 2),
  ];
  for (const operation of operations) {
    for (const phase of ["headers", "success body", "error body"]) {
      let calls = 0;
      const test = harness(async () => {
        calls++;
        if (phase === "headers") return new Promise(() => {});
        return { ok: phase === "success body", json: () => new Promise(() => {}) };
      });
      const pending = operation(test.api);
      await Promise.resolve();
      for (const callback of test.timers.values()) callback();
      await assert.rejects(pending, /may have succeeded.*Nothing is retried automatically/);
      assert.equal(calls, 1);
      assert.equal(test.timers.size, 0);
    }
  }
  const requests = [];
  const test = harness(async (_, init) => {
    requests.push(init);
    return { ok: true, json: async () => ({ status: "ready", events: [{ shot_type: "fg2", point_value_source: null }] }) };
  });
  const normalized = await test.api.swapReviewTeams("token", 1, 2);
  assert.equal(requests[0].body, undefined);
  assert.equal(normalized.events[0].shot_type, "fg_unknown");
  await test.api.swapReviewTeams("token", 1, 2, "intent");
  assert.equal(JSON.parse(requests[1].body).client_request_id, "intent");
  const mock = harness(() => { throw new Error("Must not fetch"); }, true);
  mock.api.forceMock("token", 1, 2);
  assert.equal((await mock.api.swapReviewTeams("token", 1, 2)).status, "ready");
  assert.equal(mock.api.isUsingMock("token", 1, 2), true);
  assert.equal(mock.api.isUsingMock(), false);
  mock.api.forceMock();
  assert.equal(mock.api.isUsingMock("token", 1, 3), false);
  let realCalls = 0;
  const scoped = harness(async () => {
    realCalls++;
    return { ok: true, json: async () => ({ status: "ready", events: [] }) };
  }, true);
  scoped.api.forceMock("token", 1, 2);
  await scoped.api.swapReviewTeams("token", 1, 2);
  for (const scope of [["token", 1, 3], ["other", 1, 2], ["token", 2, 2]]) {
    await scoped.api.fetchReviewEvents(...scope);
    assert.equal(scoped.api.isUsingMock(...scope), false);
  }
  await scoped.api.swapReviewTeams("token", 1, 2);
  assert.equal(realCalls, 3);
  const failing = harness(async () => { throw new Error("offline"); }, true);
  for (const operation of operations) {
    await assert.rejects(operation(failing.api), /may have succeeded/);
    assert.equal(failing.api.isUsingMock("token", 1, 2), false);
  }
  assert.equal(failing.fakeCalls.length, 0);
  let unavailable = false;
  const fallback = harness(async () => {
    if (unavailable) return { ok: false, status: 404, json: async () => ({}) };
    return { ok: true, json: async () => ({ status: "ready", events: [] }) };
  }, true);
  await fallback.api.fetchReviewEvents("token", 1, 2);
  unavailable = true;
  await fallback.api.fetchReviewEvents("token", 1, 3);
  assert.equal(fallback.api.isUsingMock("token", 1, 3), true);
  await assert.rejects(fallback.api.fetchReviewEvents("token", 1, 2), /no longer available/);
  assert.equal(fallback.api.isUsingMock("token", 1, 2), false);
  assert.equal(fallback.fakeCalls.length, 1);
  console.log("Review mutations: headers/success/error body deadlines, no replay, optional swap body, normalization, explicit dev mock passed.");
}
main().catch(error => { console.error(error); process.exitCode = 1; });
