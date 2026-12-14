const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");

const filename = path.join(__dirname, "../app/dashboard/page.tsx");
const source = fs.readFileSync(process.argv[2] || filename, "utf8");
const parsed = ts.createSourceFile(filename, source, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
let callback;
function visit(node) {
  if (ts.isCallExpression(node) && node.expression.getText(parsed) === "useEffect"
      && node.arguments[0]?.getText(parsed).includes("fetchGameFilm(authToken, filmTeamId)")) {
    callback = node.arguments[0];
  }
  ts.forEachChild(node, visit);
}
visit(parsed);
assert.ok(callback, "Actual library effect must exist");
const output = ts.transpileModule(`globalThis.subject = ${callback.getText(parsed)};`, {
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS },
}).outputText;

function deferred() {
  let resolve;
  let reject;
  const promise = new Promise((success, failure) => { resolve = success; reject = failure; });
  return { promise, resolve, reject };
}

function mount() {
  const films = deferred();
  const clips = deferred();
  const state = {};
  const context = { Error, authToken: "synthetic-token", filmTeamId: 3,
    dataScope: {}, filmRequestVersion: { current: 0 },
    fetchGameFilm: () => films.promise, fetchTeamClips: () => clips.promise };
  for (const field of ["LibraryScope", "ClipList", "FilmError", "ClipError", "FilmList",
    "FilmLoading", "ClipLoading", "FilmListTeamId", "FilmListToken"]) {
    context[`set${field}`] = (value) => { state[field] = value; };
  }
  vm.runInNewContext(output, context, { filename });
  const cleanup = context.subject();
  return { films, clips, state, cleanup, context };
}

const settle = () => new Promise((resolve) => setImmediate(resolve));

async function main() {
  let passed = 0;
  let failed = 0;
  async function check(name, run) {
    try { await run(mount()); passed += 1; console.log(`PASS ${name}`); }
    catch (error) { failed += 1; console.error(`FAIL ${name}: ${error.message}`); }
  }
  await check("film remains usable when clips fail", async (harness) => {
    harness.films.resolve([{ id: 1 }]);
    harness.clips.reject(new Error("Clips unavailable"));
    await settle();
    assert.equal(harness.state.FilmList[0].id, 1);
    assert.equal(harness.state.FilmError, null);
    assert.equal(harness.state.ClipError, "Clips unavailable");
    assert.equal(harness.state.FilmLoading, false);
  });
  await check("clips remain usable when film listing fails", async (harness) => {
    harness.films.reject(new Error("Film unavailable"));
    harness.clips.resolve([{ id: 2 }]);
    await settle();
    assert.equal(harness.state.ClipList[0].id, 2);
    assert.equal(harness.state.ClipError, null);
    assert.equal(harness.state.FilmError, "Film unavailable");
  });
  await check("film can finish while clips are still pending", async (harness) => {
    harness.films.resolve([{ id: 1 }]);
    await settle();
    assert.equal(harness.state.FilmLoading, false);
    assert.equal(harness.state.ClipLoading, true);
    assert.equal(harness.state.FilmList[0].id, 1);
    harness.clips.resolve([]);
    await settle();
  });
  await check("clips can finish while films are still pending", async (harness) => {
    harness.clips.resolve([{ id: 2 }]);
    await settle();
    assert.equal(harness.state.ClipLoading, false);
    assert.equal(harness.state.FilmLoading, true);
    harness.films.resolve([]);
    await settle();
  });
  await check("both failures retain independent feedback", async (harness) => {
    harness.films.reject(new Error("Film unavailable"));
    harness.clips.reject(new Error("Clips unavailable"));
    await settle();
    assert.equal(harness.state.FilmError, "Film unavailable");
    assert.equal(harness.state.ClipError, "Clips unavailable");
    assert.equal(harness.state.FilmLoading, false);
    assert.equal(harness.state.ClipLoading, false);
  });
  await check("empty successful lists remain known empty", async (harness) => {
    harness.films.resolve([]);
    harness.clips.resolve([]);
    await settle();
    assert.equal(harness.state.FilmList.length, 0);
    assert.equal(harness.state.ClipList.length, 0);
    assert.equal(harness.state.FilmError, null);
    assert.equal(harness.state.ClipError, null);
  });
  await check("scope cleanup ignores late successes", async (harness) => {
    harness.cleanup();
    const before = JSON.stringify(harness.state);
    harness.films.resolve([{ id: 1 }]);
    harness.clips.resolve([{ id: 2 }]);
    await settle();
    assert.equal(JSON.stringify(harness.state), before);
  });
  await check("newer library version ignores late failures", async (harness) => {
    harness.context.filmRequestVersion.current += 1;
    const before = JSON.stringify(harness.state);
    harness.films.reject(new Error("Stale film failure"));
    harness.clips.reject(new Error("Stale clip failure"));
    await settle();
    assert.equal(JSON.stringify(harness.state), before);
  });
  console.log(`${passed} passed; ${failed} failed`);
  process.exitCode = failed ? 1 : 0;
}
main().catch((error) => { console.error(error); process.exitCode = 1; });
