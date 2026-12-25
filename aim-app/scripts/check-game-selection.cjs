const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const ts = require("typescript");
const path = require("node:path");
const dashboard = fs.readFileSync(path.join(__dirname, "../app/dashboard/page.tsx"), "utf8");
const parsed = ts.createSourceFile("page.tsx", dashboard, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
const declarations = {};
function visit(node) {
  if (ts.isVariableDeclaration(node)) declarations[node.name.getText(parsed)] = node.initializer?.getText(parsed);
  ts.forEachChild(node, visit);
}
visit(parsed);
const compile = (source) => ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.React } }).outputText;
const selectorExports = {};
vm.runInNewContext(compile(fs.readFileSync(path.join(__dirname, "../components/GameSelector.tsx"), "utf8")), {
  exports: selectorExports, require: () => ({ formatLocalDateTime: (value) => value }),
  React: { createElement: (type, props, ...children) => ({ type, props, children }) },
});
const games = [
  { id: 31, matchup: "Home vs Away", scheduled_at: "2026-12-01T12:00:00Z" },
  { id: 32, matchup: "Home vs Away", scheduled_at: "2026-12-22T12:00:00Z" },
];
const scope = {};
const context = { gamesScope: scope, dataScope: scope, gamesList: games, filmGameSelection: { scope, value: "32" }, selectedGameId: selectorExports.selectedGameId };
const evaluate = () => vm.runInNewContext(`filmGames = ${declarations.filmGames}; filmGameValue = ${declarations.filmGameValue}; selectedGameId(filmGameValue, filmGames)`, context);
assert.equal(evaluate(), 32);
context.dataScope = {};
assert.equal(evaluate(), null, "Team/token switch must invalidate selection before effects");
context.gamesScope = context.dataScope;
context.gamesList = [{ ...games[0], id: 99 }];
assert.equal(evaluate(), null);
context.filmGameSelection = null;
assert.equal(evaluate(), null, "Never select the first game automatically");
context.filmGameSelection = { scope: context.dataScope, value: "32" };
assert.equal(evaluate(), null, "Missing game is optional, not replaced by another matchup");
const tree = selectorExports.default({ games, value: "32", onChange() {} });
const options = tree.children.find((child) => child?.type === "select").children[1];
assert.notEqual(options[0].children.join(""), options[1].children.join(""));
assert.ok(options[0].children.includes(games[0].scheduled_at));
assert.ok(options[1].children.includes(32));
assert.match(declarations.handleFilmUpload, /game_id: selectedGameId\(filmGameValue, filmGames\)/);
assert.match(declarations.handleFilmUpload, /gameId: selectedGameId\(filmGameValue, filmGames\)/);
assert.match(declarations.runFilmUpload, /gameId: job.gameId/);
console.log("Game selection: actual-source ID, date labels, scope invalidation, optional defaults and upload wiring passed");

(async () => {
  for (const method of ["file", "link"]) {
    for (const value of ["32", "", "999"]) {
      const calls = [];
      const scope = {};
      const context = {
        Error, String, crypto: require("node:crypto"), authToken: "token", filmTeamId: 3,
        filmSubmitLock: { current: false }, filmImportOwner: { current: null }, pendingFilm: null, teams: [], uploadMethod: method,
        linkImportEnabled: true, filmGameValue: value, filmGames: games,
        selectedGameId: selectorExports.selectedGameId, validateFilmLink: () => null, validateFilmFile: () => null,
        dataScope: scope, activeDataScope: { current: scope }, filmImportIntents: { current: new Map() },
        FormData: class { get(name) { return ({ title: "Game", source_url: "https://synthetic.invalid/video" })[name] ?? null; } },
        setFilmStatus() {}, setFilmFeedback() {}, setFilmProgress() {}, setFilmRefreshTick() {},
        runFilmUpload: async (job) => { calls.push(job); return false; },
        importGameFilm: async (token, team, payload) => { calls.push(payload); throw new Error("Synthetic failure"); },
        TeamApiError: class extends Error {},
      };
      vm.runInNewContext(compile(`globalThis.submit = ${declarations.handleFilmUpload}`), context);
      await context.submit({ preventDefault() {}, currentTarget: { querySelector: () => ({ files: [{ size: 5 }] }) } });
      assert.equal(calls.length, 1);
      assert.equal(calls[0][method === "file" ? "gameId" : "game_id"], value === "32" ? 32 : null);
    }
  }
  for (const mode of ["success", "lost-response", "read-failure", "scope-change"]) {
    const scope = {};
    const old = { id: 7, game_id: null, status: "ready" };
    const unrelated = { id: 8, title: "Keep me" };
    const linked = { ...old, game_id: 32 };
    let films = [old, unrelated], patches = 0, reads = 0;
    const context = {
      Error, authToken: "token", filmTeamId: 3, dataScope: scope, activeDataScope: { current: scope }, filmGames: games,
      filmRequestVersion: { current: 0 }, setFilmRefreshTick() {},
      setFilmList: (update) => { films = update(films); },
      associateGameFilm: async (token, team, upload, game) => {
        patches += 1;
        assert.deepEqual([team, upload, game], [3, 7, 32]);
        if (mode === "scope-change") context.activeDataScope.current = {};
        if (mode === "lost-response" || mode === "read-failure") throw new Error("Lost response");
        return linked;
      },
      fetchGameUpload: async () => { reads += 1; if (mode === "read-failure") throw new Error("Unavailable"); return linked; },
    };
    vm.runInNewContext(compile(`globalThis.associate = ${declarations.handleAssociateFilm}`), context);
    if (mode === "read-failure") await assert.rejects(context.associate(7, 32), /could not be confirmed/);
    else await context.associate(7, 32);
    assert.equal(patches, 1, "Never replay PATCH automatically");
    assert.equal(reads, ["lost-response", "read-failure"].includes(mode) ? 1 : 0);
    assert.equal(films[1], unrelated, "Preserve unrelated row identity and state");
    assert.equal(films[0], ["success", "lost-response"].includes(mode) ? linked : old);
  }
  console.log("Actual intake callbacks and association recovery: ID payloads, reconciliation, scope guards and unrelated state passed");
})().catch((error) => { console.error(error); process.exitCode = 1; });
