const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");
const timers = new Map();
const calls = [];
let respond;
const exportsObject = {};
vm.runInNewContext(ts.transpileModule(fs.readFileSync(path.join(__dirname, "../lib/teamApi.ts"), "utf8"), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
}).outputText, {
  exports: exportsObject, process: { env: {} }, Error, DOMException, AbortController,
  setTimeout(callback, delay) { assert.equal(delay, 30000); const key = {}; timers.set(key, callback); return key; },
  clearTimeout(key) { timers.delete(key); },
  fetch: (...args) => { calls.push(args); return respond(); },
});
(async () => {
  for (const [invoke, method] of [
    [() => exportsObject.createGame("token", 3, { matchup: "Home vs Away", scheduled_at: "2026-12-22", client_request_id: "stable-id" }), "POST"],
    [() => exportsObject.associateGameFilm("token", 3, 7, 32), "PATCH"],
  ]) {
    for (const phase of ["headers", "success body", "error body"]) {
      const never = () => new Promise(() => {});
      respond = phase === "headers" ? never : async () => ({ ok: phase === "success body", status: 503, json: never });
      const count = calls.length;
      const pending = invoke();
      const rejected = assert.rejects(pending, /took too long/);
      for (const callback of [...timers.values()]) callback();
      await rejected;
      assert.equal(calls.length, count + 1);
      assert.equal(calls.at(-1)[1].method, method);
      assert.equal(calls.at(-1)[1].signal.aborted, true);
      assert.equal(timers.size, 0);
    }
  }
  console.log("Game POST/association PATCH: bounded headers and both bodies; no automatic replay passed");
})().catch((error) => { console.error(error); process.exitCode = 1; });
