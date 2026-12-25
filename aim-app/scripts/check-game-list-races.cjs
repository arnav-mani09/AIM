const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");

const filename = path.resolve(__dirname, "../app/dashboard/page.tsx");
const source = fs.readFileSync(process.argv[2] || filename, "utf8");
const parsed = ts.createSourceFile(filename, source, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
let read, readDependencies, create, gamesView, gameForm, retry;
function visit(node) {
  if (ts.isCallExpression(node) && node.expression.getText(parsed) === "useEffect"
      && node.arguments[0]?.getText(parsed).includes("fetchGames(authToken, filmTeamId)")) {
    read = node.arguments[0].getText(parsed);
    readDependencies = node.arguments[1].getText(parsed);
  }
  if (ts.isVariableDeclaration(node) && node.name.getText(parsed) === "handleCreateGame") create = node.initializer.getText(parsed);
  if (ts.isJsxElement(node) && node.openingElement.tagName.getText(parsed) === "div"
      && node.getText(parsed).includes('>Team games</p>')) gamesView = node.getText(parsed);
  if (ts.isJsxElement(node) && node.openingElement.tagName.getText(parsed) === "form"
      && node.openingElement.getText(parsed).includes("handleCreateGame")) gameForm = node.getText(parsed);
  if (ts.isJsxElement(node) && node.openingElement.tagName.getText(parsed) === "button"
      && node.getText(parsed).includes('Retry games')) {
    retry = node.openingElement.attributes.properties.find((attribute) => attribute.name?.getText(parsed) === "onClick")?.initializer.expression.getText(parsed);
  }
  ts.forEachChild(node, visit);
}
visit(parsed);
assert.ok(read && create, "Actual games read and create callbacks must exist");
const output = ts.transpileModule(`globalThis.read = ${read}; globalThis.create = ${create}; globalThis.render = () => (${gamesView}); globalThis.renderForm = () => (${gameForm}); globalThis.retry = ${retry || "undefined"};`, {
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.React },
}).outputText;
function deferred() {
  let resolve, reject;
  const promise = new Promise((success, failure) => { resolve = success; reject = failure; });
  return { promise, resolve, reject };
}
function mount() {
  const snapshot = deferred(), write = deferred(), scope = {};
  const state = { GamesList: [], GamesRefreshTick: 0 };
  const requests = [];
  const context = {
    Error, Date, authToken: "synthetic-token", filmTeamId: 3, dataScope: scope,
    activeDataScope: { current: scope }, gameSubmitOwner: { current: null },
    gameCreateIntent: { current: null }, crypto: require("node:crypto"),
    gamesReadScope: { current: null },
    React: { createElement: (type, props, ...children) => ({ type, props, children }) },
    Link: "Link", formatLocalDateTime: () => "date",
    GameFilmStats: "GameFilmStats", filmListTeamId: 3, filmListToken: "synthetic-token", filmList: [],
    libraryScope: scope, filmLoading: false, filmError: null, setFilmRefreshTick() {},
    teams: [],
    newGameForm: { matchup: "Home vs Away", scheduledAt: "2026-12-22T12:00", location: "Gym" },
    fetchGames: (...args) => {
      const request = requests.length ? deferred() : snapshot;
      requests.push({ ...request, args });
      return request.promise;
    },
    writes: 0,
    createGame: () => { context.writes += 1; return write.promise; },
  };
  state.NewGameForm = context.newGameForm;
  for (const field of ["GamesScope", "GamesList", "GamesError", "NewGameError", "NewGameStatus", "GamesLoading", "NewGameForm", "GamesRefreshTick"]) {
    context[`set${field}`] = (value) => { state[field] = typeof value === "function" ? value(state[field]) : value; };
  }
  vm.runInNewContext(output, context, { filename });
  context.handleCreateGame = context.create;
  const cleanup = context.read();
  return { state, context, snapshot, write, cleanup, requests,
    run: () => context.read(),
    render: () => {
      for (const [key, value] of Object.entries(state)) context[key[0].toLowerCase() + key.slice(1)] = value;
      return JSON.stringify(context.render());
    },
    form: () => {
      for (const [key, value] of Object.entries(state)) context[key[0].toLowerCase() + key.slice(1)] = value;
      return context.renderForm();
    },
    save: () => context.create({ preventDefault() {} }) };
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
  const retrying = mount();
  retrying.snapshot.resolve([existing]);
  await settle();
  assert.equal(typeof retrying.context.retry, "function", "Games reads need a dedicated retry action");
  assert.ok(readDependencies.includes("gamesRefreshTick"), "Retry must actually rerun the read effect");
  retrying.context.retry();
  assert.equal(retrying.state.GamesRefreshTick, 1);
  retrying.cleanup();
  const cancelRetry = retrying.run();
  assert.equal(retrying.state.GamesList[0].id, 11, "Retry must preserve loaded games while pending");
  assert.ok(retrying.render().includes('/dashboard/games/11/breakdown'), "Loading must not hide saved links");
  retrying.requests[1].reject(new Error("Retry failed"));
  await settle();
  assert.equal(retrying.state.GamesList[0].id, 11);
  assert.ok(retrying.render().includes('/dashboard/games/11/breakdown'), "Read errors must not hide saved links");
  assert.ok(retrying.render().includes("Retry failed"));
  assert.equal(retrying.context.writes, 0, "Retry must never create a game");
  cancelRetry();

  for (const outcome of ["resolve", "reject"]) {
    const ordered = mount();
    ordered.cleanup();
    ordered.run();
    ordered.requests[1].resolve([saved]);
    await settle();
    const before = JSON.stringify(ordered.state);
    ordered.requests[0][outcome](outcome === "resolve" ? [existing] : new Error("Old failure"));
    await settle();
    assert.equal(JSON.stringify(ordered.state), before, "Latest read owns list, error and loading state");
  }

  for (const change of ["team", "token"]) {
    const scoped = mount();
    scoped.snapshot.resolve([existing]);
    await settle();
    scoped.cleanup();
    const cancel = scoped.run();
    cancel();
    scoped.context.dataScope = {};
    scoped.context.activeDataScope.current = scoped.context.dataScope;
    if (change === "team") scoped.context.filmTeamId = 9;
    else scoped.context.authToken = "replacement-token";
    scoped.run();
    assert.equal(scoped.state.GamesList.length, 0, "A new scope must not retain another scope's list");
    assert.equal(scoped.requests[2].args[change === "team" ? 1 : 0], change === "team" ? 9 : "replacement-token");
    scoped.requests[2].resolve([saved]);
    await settle();
    const before = JSON.stringify(scoped.state);
    scoped.requests[1].reject(new Error("Abandoned retry"));
    await settle();
    assert.equal(JSON.stringify(scoped.state), before);
  }

  const independent = mount();
  const badSave = independent.save();
  await independent.save();
  assert.equal(independent.context.writes, 1, "Rapid submits must share the submission lock");
  independent.write.reject(new Error("Write failed"));
  await badSave;
  assert.equal(independent.state.NewGameError, "Write failed");
  independent.snapshot.resolve([existing]);
  await settle();
  assert.equal(independent.state.NewGameError, "Write failed", "Read success cannot clear a write error");
  assert.ok(JSON.stringify(independent.form()).includes("Write failed"), "Write errors stay visible beside the form");
  assert.equal(independent.state.GamesError, null);
  assert.ok(independent.render().includes('/dashboard/games/11/breakdown'));

  const readError = mount();
  readError.snapshot.reject(new Error("Read unavailable"));
  await settle();
  const newSave = readError.save();
  assert.equal(readError.state.GamesError, "Read unavailable", "Starting a write cannot clear a read error");
  readError.write.resolve(saved);
  await newSave;
  assert.equal(readError.state.GamesError, "Read unavailable");
  assert.ok(readError.render().includes('/dashboard/games/22/breakdown'));

  for (const field of ["matchup", "scheduledAt", "location"]) {
    const editing = mount();
    const pendingSave = editing.save();
    const inputs = editing.form().children.filter((child) => child?.type === "label")
      .flatMap((label) => label.children).filter((child) => child?.type === "input");
    inputs[["matchup", "scheduledAt", "location"].indexOf(field)].props.onChange({ target: { value: "New draft" } });
    editing.write.resolve(saved);
    await pendingSave;
    assert.equal(editing.state.NewGameForm[field], "New draft", "An earlier save must preserve newer editable fields");
    assert.equal(editing.state.GamesList[0].id, 22);
  }
  assert.equal(race.state.NewGameForm.matchup, "", "An unchanged submitted draft should clear");
  const locked = mount();
  const inFlight = locked.save();
  locked.cleanup();
  locked.run();
  assert.equal(locked.state.NewGameStatus, "loading", "Read retries must not reset the write status");
  await locked.save();
  assert.equal(locked.context.writes, 1, "Read retries must not release the create lock");
  locked.write.resolve(saved);
  await inFlight;
  locked.requests[1].resolve([existing]);
  await settle();
  assert.deepEqual(Array.from(locked.state.GamesList, (game) => game.id), [22, 11]);
  const committed = mount();
  const committedSave = committed.save();
  committed.snapshot.resolve([existing, { ...saved, matchup: "List snapshot" }]);
  await settle();
  committed.write.resolve(saved);
  await committedSave;
  assert.deepEqual(Array.from(committed.state.GamesList, (game) => game.id), [22, 11],
    "A list that sees the committed game before its POST response must not duplicate its ID");
  assert.equal(committed.state.GamesList[0].matchup, saved.matchup,
    "The canonical POST response must replace the list snapshot for the saved ID");
  const identities = mount();
  const payloads = [];
  identities.context.createGame = async (token, team, payload) => {
    payloads.push(payload);
    throw new Error("Ambiguous response");
  };
  await identities.save();
  await identities.save();
  assert.match(payloads[0].client_request_id, /^[0-9a-f-]{36}$/);
  assert.equal(payloads[0].client_request_id, payloads[1].client_request_id);
  identities.context.newGameForm = { ...identities.context.newGameForm, location: "Different gym" };
  await identities.save();
  assert.notEqual(payloads[1].client_request_id, payloads[2].client_request_id);
  identities.context.dataScope = {};
  identities.context.activeDataScope.current = identities.context.dataScope;
  await identities.save();
  assert.notEqual(payloads[2].client_request_id, payloads[3].client_request_id);
  identities.context.createGame = async (token, team, payload) => { payloads.push(payload); return saved; };
  await identities.save();
  await identities.save();
  assert.notEqual(payloads[4].client_request_id, payloads[5].client_request_id);
  console.log("Game list races: 16 actual-source regression groups plus UUID retry/edit/scope/success rotation passed");
})().catch((error) => { console.error(error); process.exitCode = 1; });
