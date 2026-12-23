const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");

const filename = path.resolve(__dirname, "../app/dashboard/page.tsx");
const source = fs.readFileSync(process.argv[2] || filename, "utf8");
const parsed = ts.createSourceFile(filename, source, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
let read, create;
function visit(node) {
  if (ts.isCallExpression(node) && node.expression.getText(parsed) === "useEffect"
      && node.arguments[0]?.getText(parsed).includes("fetchGames(authToken, filmTeamId)")) read = node.arguments[0].getText(parsed);
  if (ts.isVariableDeclaration(node) && node.name.getText(parsed) === "handleCreateGame") create = node.initializer.getText(parsed);
  ts.forEachChild(node, visit);
}
visit(parsed);
assert.ok(read && create, "Actual games read and create callbacks must exist");
const output = ts.transpileModule(`globalThis.read = ${read}; globalThis.create = ${create};`, {
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS },
}).outputText;
function deferred() {
  let resolve, reject;
  const promise = new Promise((success, failure) => { resolve = success; reject = failure; });
  return { promise, resolve, reject };
}
function mount() {
  const snapshot = deferred(), write = deferred(), scope = {};
  const state = { GamesList: [] };
  const context = {
    Error, Date, authToken: "synthetic-token", filmTeamId: 3, dataScope: scope,
    activeDataScope: { current: scope }, gameSubmitOwner: { current: null },
    newGameForm: { matchup: "Home vs Away", scheduledAt: "2026-12-22T12:00", location: "Gym" },
    fetchGames: () => snapshot.promise, createGame: () => write.promise,
  };
  for (const field of ["GamesScope", "GamesList", "GamesError", "NewGameStatus", "GamesLoading", "NewGameForm"]) {
    context[`set${field}`] = (value) => { state[field] = typeof value === "function" ? value(state[field]) : value; };
  }
  vm.runInNewContext(output, context, { filename });
  const cleanup = context.read();
  return { state, context, snapshot, write, cleanup, save: () => context.create({ preventDefault() {} }) };
}
const settle = () => new Promise((resolve) => setImmediate(resolve));
const saved = { id: 22, matchup: "Home vs Away" };
const existing = { id: 11, matchup: "Existing game" };

(async () => {
  const race = mount();
  const saving = race.save();
  race.write.resolve(saved);
  await saving;
  assert.equal(race.state.GamesList[0].id, 22);
  race.snapshot.resolve([existing]);
  await settle();
  assert.deepEqual(Array.from(race.state.GamesList, (game) => game.id), [22, 11],
    "A late pre-create snapshot must not hide the successfully saved game's breakdown link");

  const duplicate = mount();
  const duplicateSave = duplicate.save();
  duplicate.write.resolve(saved);
  await duplicateSave;
  duplicate.snapshot.resolve([existing, { ...saved, matchup: "Older snapshot" }]);
  await settle();
  assert.equal(duplicate.state.GamesList.length, 2);
  assert.equal(duplicate.state.GamesList[0].matchup, saved.matchup);

  const readFirst = mount();
  readFirst.snapshot.resolve([existing]);
  await settle();
  const laterSave = readFirst.save();
  readFirst.write.resolve(saved);
  await laterSave;
  assert.deepEqual(Array.from(readFirst.state.GamesList, (game) => game.id), [22, 11]);

  const failed = mount();
  const successfulSave = failed.save();
  failed.write.resolve(saved);
  await successfulSave;
  failed.snapshot.reject(new Error("Read failed"));
  await settle();
  assert.equal(failed.state.GamesList[0].id, 22);
  assert.equal(failed.state.GamesError, "Read failed");

  for (const outcome of ["resolve", "reject"]) {
    const stale = mount();
    stale.cleanup();
    const before = JSON.stringify(stale.state);
    stale.snapshot[outcome](outcome === "resolve" ? [existing] : new Error("Stale failure"));
    await settle();
    assert.equal(JSON.stringify(stale.state), before);
  }

  const switched = mount();
  const oldSave = switched.save();
  switched.cleanup();
  switched.context.activeDataScope.current = {};
  const beforeSwitch = JSON.stringify(switched.state);
  switched.write.resolve(saved);
  switched.snapshot.resolve([existing]);
  await oldSave;
  await settle();
  assert.equal(JSON.stringify(switched.state), beforeSwitch);
  console.log("Game list races: 7 actual-source regression groups passed");
})().catch((error) => { console.error(error); process.exitCode = 1; });
