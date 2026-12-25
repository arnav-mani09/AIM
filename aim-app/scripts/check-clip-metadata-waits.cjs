const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");

const timers = new Map();
const calls = [];
let respond;
const api = {};
const filename = path.join(__dirname, "../lib/teamApi.ts");
vm.runInNewContext(ts.transpileModule(fs.readFileSync(filename, "utf8"), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
}).outputText, {
  exports: api, process: { env: {} }, Error, DOMException, AbortController,
  setTimeout(callback, delay) {
    assert.equal(delay, 30000);
    const identity = {};
    timers.set(identity, callback);
    return identity;
  },
  clearTimeout(identity) { timers.delete(identity); },
  fetch(...args) { calls.push(args); return respond(); },
}, { filename });

const flush = async () => { for (let turn = 0; turn < 8; turn += 1) await Promise.resolve(); };

async function main() {
  let checks = 0;
  for (const phase of ["headers", "success body", "error body"]) {
    let bodyReads = 0;
    const never = () => new Promise(() => {});
    respond = phase === "headers" ? never : async () => ({
      ok: phase === "success body", status: 503,
      json() { bodyReads += 1; return never(); },
    });
    const previous = calls.length;
    const pending = api.fetchClip("synthetic-token", 3, 7);
    await flush();
    assert.equal(timers.size, 1, `${phase} must have a transport deadline`);
    assert.equal(bodyReads, phase === "headers" ? 0 : 1);
    const rejected = assert.rejects(pending, /Loading the clip took too long/);
    for (const callback of [...timers.values()]) callback();
    await rejected;
    assert.equal(calls.length, previous + 1);
    assert.equal(calls.at(-1)[0], "http://127.0.0.1:8000/api/v1/teams/3/clips/7");
    assert.equal(calls.at(-1)[1].headers.Authorization, "Bearer synthetic-token");
    assert.equal(calls.at(-1)[1].cache, "no-store");
    assert.equal(calls.at(-1)[1].signal.aborted, true);
    assert.equal(timers.size, 0);
    checks += 1;
  }

  const clip = { id: 7, title: "Synthetic clip" };
  respond = async () => ({ ok: true, json: async () => clip });
  assert.deepEqual(await api.fetchClip("synthetic-token", 3, 7), clip);
  assert.equal(timers.size, 0);
  checks += 1;

  respond = async () => ({ ok: false, status: 404, json: async () => ({ detail: "Clip not found" }) });
  await assert.rejects(api.fetchClip("synthetic-token", 3, 7), (error) =>
    error instanceof api.TeamApiError && error.status === 404 && error.message === "Clip not found");
  assert.equal(timers.size, 0);
  checks += 1;

  respond = async () => ({ ok: false, status: 503, json: async () => { throw new Error("Synthetic invalid JSON"); } });
  await assert.rejects(api.fetchClip("synthetic-token", 3, 7), (error) =>
    error instanceof api.TeamApiError && error.status === 503 && error.message === "Request failed");
  assert.equal(timers.size, 0);
  checks += 1;

  const disconnected = new Error("Synthetic offline connection");
  respond = async () => { throw disconnected; };
  await assert.rejects(api.fetchClip("synthetic-token", 3, 7), (error) => error === disconnected);
  assert.equal(timers.size, 0);
  checks += 1;
  console.log(`Clip metadata: ${checks} transport checks passed; bounded headers/bodies, typed errors, no replay`);
}

main().catch((error) => { console.error(error); process.exitCode = 1; });
