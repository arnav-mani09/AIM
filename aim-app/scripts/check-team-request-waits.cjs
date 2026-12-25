const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");

const timers = new Map();
const calls = [];
let nextTimer = 0;
let respond;
const subject = { exports: {} };
const filename = path.resolve(__dirname, "../lib/teamApi.ts");
vm.runInNewContext(ts.transpileModule(fs.readFileSync(filename, "utf8"), {
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS },
}).outputText, {
  module: subject, exports: subject.exports, process, Error, DOMException, AbortController,
  setTimeout(callback, delay) {
    assert.equal(delay, 30_000);
    timers.set(++nextTimer, callback);
    return nextTimer;
  },
  clearTimeout: (id) => timers.delete(id),
  fetch: (...args) => { calls.push(args); return respond(...args); },
}, { filename });
const api = subject.exports;
const never = () => new Promise(() => {});
const flush = async () => { for (let step = 0; step < 20; step++) await Promise.resolve(); };
const payload = { name: "Test team", client_request_id: "stable-create-identity" };
const importPayload = { title: "Test film", source_url: "https://synthetic.invalid/film.mp4", client_request_id: "stable-import-identity" };
const actions = [
  [() => api.createTeam("token", payload), /Refresh your teams/],
  [() => api.joinTeam("token", "INVITE"), /Refresh your teams/],
  [() => api.importGameFilm("token", 2, importPayload), /Refresh the film library/],
];

(async () => {
  for (const [invoke, recoveryMessage] of actions) {
    for (const phase of ["headers", "success body", "error body"]) {
      respond = phase === "headers" ? never : async () => ({ ok: phase === "success body", status: 409, json: never });
      const before = calls.length;
      const pending = invoke();
      const rejected = assert.rejects(pending, (error) => {
        assert.match(error.message, /took too long.*may have succeeded.*retry without changing your entries/);
        assert.match(error.message, recoveryMessage);
        assert.doesNotMatch(error.message, /Upload|Resume/);
        return true;
      });
      await flush();
      assert.equal(timers.size, 1);
      for (const callback of [...timers.values()]) callback();
      await rejected;
      assert.equal(calls.length, before + 1, "No automatic POST replay");
      assert.equal(calls.at(-1)[1].method, "POST");
      assert.equal(calls.at(-1)[1].signal.aborted, true);
      assert.equal(timers.size, 0);
      await flush();
      assert.equal(calls.length, before + 1);
    }
    for (const body of [null, 42, "bad", { detail: [null, { msg: "Invalid invite" }] }, { detail: "Forbidden" }, "malformed JSON"]) {
      respond = async () => ({ ok: false, status: 403, json: async () => {
        if (body === "malformed JSON") throw new SyntaxError("Invalid JSON");
        return body;
      } });
      await assert.rejects(invoke(), (error) => {
        assert.ok(error instanceof api.TeamApiError);
        assert.equal(error.status, 403);
        assert.equal(error.message, body?.detail === "Forbidden" ? "Forbidden" : Array.isArray(body?.detail) ? "Invalid value. Invalid invite" : "Request failed");
        return true;
      });
      assert.equal(timers.size, 0);
    }
    const membership = { id: 1, team: { id: 2, name: "Test team" } };
    respond = async () => ({ ok: true, json: async () => membership });
    assert.equal(await invoke(), membership);
    assert.equal(timers.size, 0);
  }
  const createCalls = calls.filter(([url]) => url.endsWith("/api/v1/teams"));
  assert.ok(createCalls.length > 1);
  for (const [, init] of createCalls) assert.equal(JSON.parse(init.body).client_request_id, payload.client_request_id);
  assert.equal(payload.client_request_id, "stable-create-identity");
  const importCalls = calls.filter(([url]) => url.endsWith("/film/import"));
  assert.ok(importCalls.length > 1);
  for (const [, init] of importCalls) assert.equal(JSON.parse(init.body).client_request_id, importPayload.client_request_id);
  assert.equal(importPayload.client_request_id, "stable-import-identity");
  console.log("Team/import request waits: bounded headers/success/error bodies, single POST, stable identity, typed HTTP errors passed.");
})().catch((error) => { console.error(error); process.exitCode = 1; });
