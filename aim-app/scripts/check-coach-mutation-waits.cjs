const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");

const timers = new Map();
const calls = [];
const subject = {};
let respond;
vm.runInNewContext(ts.transpileModule(fs.readFileSync(path.join(__dirname, "../lib/teamApi.ts"), "utf8"), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
}).outputText, {
  exports: subject, process: { env: {} }, Error, DOMException, AbortController,
  setTimeout(callback, delay) {
    assert.equal(delay, 30000);
    const key = {};
    timers.set(key, callback);
    return key;
  },
  clearTimeout(key) { timers.delete(key); },
  fetch(...args) { calls.push(args); return respond(); },
});

const operations = [
  ["possession create", () => subject.createPossession("token", 3, 5, { shot_made: true, shot_zone: "paint" }), "POST"],
  ["possession update", () => subject.updatePossession("token", 3, 5, 8, { shot_made: false }), "PATCH"],
  ["possession delete", () => subject.deletePossession("token", 3, 5, 8), "DELETE"],
  ["film processing retry", () => subject.retryFilmProcessing("token", 3, 7), "POST"],
  ["film delete", () => subject.deleteGameFilm("token", 3, 7), "DELETE"],
  ["invite create", () => subject.createInvite("token", 3, { max_uses: 1 }), "POST"],
  ["roster load", () => subject.fetchPlayers("token", 3), "GET"],
  ["roster create", () => subject.createPlayer("token", 3, { name: "Coach fixture", jersey_number: "00" }), "POST"],
  ["roster edit", () => subject.updatePlayer("token", 3, 9, { name: "Edited fixture", jersey_number: "00" }), "PATCH"],
  ["segment load", () => subject.fetchFilmSegments("token", 3, 7), "GET"],
  ["segment create", () => subject.createFilmSegment("token", 3, 7, {
    start_second: 2, end_second: 8, client_request_id: "segment-intent",
  }), "POST"],
  ["segment publish", () => subject.publishFilmSegment("token", 3, 7, 11, "publish-intent"), "POST"],
  ["clip list", () => subject.fetchTeamClips("token", 3), "GET"],
  ["clip delete", () => subject.deleteClip("token", 3, 12), "DELETE"],
];

(async () => {
  let checks = 0;
  for (const [, invoke] of operations.slice(0, 2)) {
    for (const phase of ["network", "success body"]) {
      respond = async () => {
        if (phase === "network") throw new TypeError("Failed to fetch");
        return { ok: true, status: 200, json: async () => { throw new SyntaxError("Invalid JSON"); } };
      };
      const count = calls.length;
      await assert.rejects(invoke(), /may have succeeded.*Refresh and inspect.*before deliberately retrying.*Nothing is retried automatically/);
      assert.equal(calls.length, count + 1);
      assert.equal(timers.size, 0);
    }
    for (const status of [401, 403, 404, 409, 422, 503]) {
      respond = async () => ({ ok: false, status, json: async () => { throw new SyntaxError("Invalid JSON"); } });
      await assert.rejects(invoke(), error => error instanceof subject.TeamApiError && error.status === status);
    }
  }
  for (const [label, invoke, method] of operations) {
    for (const phase of ["headers", "success body", "error body"]) {
      if (method === "DELETE" && phase === "success body") continue;
      const never = () => new Promise(() => {});
      respond = phase === "headers" ? never : async () => ({ ok: phase === "success body", status: 503, json: never });
      const count = calls.length;
      const pending = invoke();
      const rejection = assert.rejects(pending, /took too long/, `${label}: ${phase}`);
      for (const callback of [...timers.values()]) callback();
      await rejection;
      assert.equal(calls.length, count + 1, `${label} never replays`);
      assert.equal(calls.at(-1)[1].method || "GET", method);
      assert.equal(calls.at(-1)[1].signal.aborted, true);
      assert.equal(timers.size, 0);
      checks += 1;
    }
    for (const payload of [null, 7, "bad", { detail: [null, { msg: "Invalid fixture" }] }]) {
      respond = async () => ({ ok: false, status: 502, json: async () => payload });
      await assert.rejects(invoke(), (error) => error instanceof subject.TeamApiError && error.status === 502);
      assert.equal(timers.size, 0);
      checks += 1;
    }
  }
  respond = async () => ({ ok: true, json: async () => ({ id: 11 }) });
  await subject.createFilmSegment("token", 3, 7, { start_second: 2, end_second: 8, client_request_id: "segment-intent" });
  assert.equal(JSON.parse(calls.at(-1)[1].body).client_request_id, "segment-intent");
  await subject.publishFilmSegment("token", 3, 7, 11, "publish-intent");
  assert.equal(JSON.parse(calls.at(-1)[1].body).client_request_id, "publish-intent");
  await subject.publishFilmSegment("token", 3, 7, 11);
  assert.equal(calls.at(-1)[1].body, undefined, "legacy publication sends no body");
  respond = async () => ({ ok: true, status: 204, json() { throw new Error("DELETE must not read an empty body"); } });
  await subject.deleteClip("token", 3, 12);
  await subject.deleteGameFilm("token", 3, 7);
  assert.equal(timers.size, 0);
  console.log(`Coach mutation waits: ${checks + 5} checks passed; bounded headers/bodies, typed errors, stable identity, empty DELETE, no replay`);
})().catch((error) => { console.error(error); process.exitCode = 1; });
