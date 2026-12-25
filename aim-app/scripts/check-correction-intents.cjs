const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");
const { webcrypto } = require("node:crypto");
const compile = source => ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS } }).outputText;
const read = file => fs.readFileSync(path.join(__dirname, "..", file), "utf8");
const values = new Map();
let fail = false;
const sessionStorage = {
  getItem(key) { if (fail) throw Error("blocked"); return values.get(key) ?? null; },
  setItem(key, value) { if (fail) throw Error("quota"); values.set(key, value); },
  removeItem(key) { if (fail) throw Error("blocked"); values.delete(key); },
};
function helper(crypto = webcrypto, store = sessionStorage) {
  const module = { exports: {} };
  vm.runInNewContext(compile(read("lib/correctionIntent.ts")), { module, exports: module.exports, crypto, TextEncoder, Uint8Array, window: { sessionStorage: store } });
  return module.exports;
}
const api = helper();
const scope = { token: "secret-token", team: 4, resource: "film:11", operation: "shot" };
function handler(name, context, manual = false) {
  const source = read(manual ? "app/dashboard/games/[gameId]/breakdown/page.tsx" : "app/dashboard/film/[uploadId]/review/page.tsx");
  const parsed = ts.createSourceFile("page.tsx", source, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  let declaration;
  function visit(node) {
    if (ts.isVariableDeclaration(node) && node.name.getText(parsed) === name) declaration = node;
    ts.forEachChild(node, visit);
  }
  visit(parsed);
  return vm.runInNewContext(compile(`(() => { const ${declaration.getText(parsed)}; return ${name}; })()`), context);
}
async function main() {
  const original = await api.prepareCorrection(scope, { t: 12, team: "valley" });
  const remounted = await helper().prepareCorrection(scope, { t: 99, team: "opponent" });
  assert.equal(remounted.id, original.id);
  assert.equal(remounted.payload.t, 12);
  assert.ok(!JSON.stringify([...values]).includes(scope.token));
  for (const change of [{ token: "other" }, { team: 5 }, { resource: "film:12" }, { operation: "swap" }]) {
    assert.notEqual((await api.prepareCorrection({ ...scope, ...change }, {})).id, original.id);
  }
  api.confirmCorrection(original);
  const next = await api.prepareCorrection(scope, { t: 100 });
  assert.notEqual(next.id, original.id);
  api.confirmCorrection(original);
  assert.equal((await api.prepareCorrection(scope, {})).id, next.id, "Old confirmation cannot erase replacement");
  await api.abandonCorrection(scope);
  assert.notEqual((await api.prepareCorrection(scope, {})).id, next.id);
  for (const name of ["addShot", "addPlay"]) {
    values.clear();
    let writes = [], rows = [], late = false;
    const context = {
      ...api, token: scope.token, teamId: 4, uploadId: 11,
      savingRef: { current: false }, loadVersionRef: { current: 0 }, data: { status: "ready" },
      videoRef: { current: { currentTime: 12 } }, selected: { t: 1, team: "valley" },
      useCallback: callback => callback, setSaving() {}, setActionError() {}, setSelectedId() {},
      setEvents(update) { rows = update(rows); }, setPlays(update) { rows = update(rows); },
    };
    const write = async (...args) => {
      writes.push(args[3]);
      if (late) context.loadVersionRef.current++;
      if (writes.length === 1) throw Error("lost response");
      return { id: 7 };
    };
    context.addReviewShot = write;
    context.addReviewPlay = write;
    await handler(name, context)("to", "valley");
    context.videoRef.current.currentTime = 88;
    await handler(name, { ...context, ...helper(), savingRef: { current: false }, loadVersionRef: { current: 0 } })("reb", "opponent");
    assert.equal(JSON.stringify(writes[1]), JSON.stringify(writes[0]), `${name}: remount/playback retry freezes payload and ID`);
    assert.equal(rows.length, 1);
    await handler(name, context)("to", "valley");
    assert.notEqual(writes[2].client_request_id, writes[1].client_request_id);
    assert.equal(rows.length, 1, "ID-deduplicated local rows");
    fail = true;
    await handler(name, context)("to", "valley");
    assert.equal(writes.length, 3, "Preparation failure must never send");
    fail = false;
    late = true;
    await handler(name, context)("to", "valley");
    assert.equal(values.size, 1, "Late scope response must not clear persisted intent");
  }
  fail = true;
  await assert.rejects(api.prepareCorrection(scope, {}), /No change was sent/);
  fail = false;
  await assert.rejects(helper({}).prepareCorrection(scope, {}), /No change was sent/);
  await assert.rejects(helper(webcrypto, { getItem() { return null; }, setItem() {} }).prepareCorrection(scope, {}), /No change was sent/, "Silent write failures must fail readback");
  values.clear();
  const corrupt = await api.prepareCorrection(scope, {});
  values.set(corrupt.key, "not-json");
  await assert.rejects(api.prepareCorrection(scope, {}), /No change was sent/, "Corrupt records must not silently rotate");
  values.clear();
  const swapWrites = [];
  const swapContext = {
    ...api, token: scope.token, teamId: 4, uploadId: 11, data: { status: "ready" },
    savingRef: { current: false }, loadVersionRef: { current: 0 }, useCallback: callback => callback,
    setSaving() {}, setActionError() {}, setSwapping() {}, setData() {}, setEvents() {}, setPlays() {}, setLoadError() {},
    async swapReviewTeams(...args) { swapWrites.push(args[3]); if (swapWrites.length === 1) throw Error("lost"); return { events: [] }; },
  };
  await handler("swapTeams", swapContext)();
  await handler("swapTeams", { ...swapContext, ...helper() })();
  assert.equal(swapWrites[0], swapWrites[1], "Swap ID survives remount until acknowledgment");
  await handler("swapTeams", swapContext)();
  assert.notEqual(swapWrites[2], swapWrites[1]);
  fail = true;
  await handler("swapTeams", swapContext)();
  assert.equal(swapWrites.length, 3);
  fail = false;
  values.clear();
  const manualWrites = [];
  let message = "";
  const manualContext = {
    ...api, token: scope.token, teamId: "4", gameId: 11, editingId: null,
    selectedZone: "paint", selectedPlayerId: 9, made: "made", valueChosen: true, value: 2,
    videoSecond: 12, notes: "draft", possessionSaveLock: { current: false },
    correctionVersion: { current: 1 }, draftRevision: { current: 1 },
    setFormStatus() {}, setFormMessage(value) { message = value; }, resetForm() {}, refresh() {},
    async createPossession(...args) { manualWrites.push(args[3]); if (manualWrites.length === 1) throw Error("lost"); },
  };
  const event = { preventDefault() {} };
  await handler("handleSubmit", manualContext, true)(event);
  await handler("handleSubmit", { ...manualContext, ...helper(), draftRevision: { current: 99 } }, true)(event);
  assert.equal(JSON.stringify(manualWrites[0]), JSON.stringify(manualWrites[1]), "Same manual draft reuses identity after reload despite revision changes");
  await handler("handleSubmit", manualContext, true)(event);
  assert.notEqual(manualWrites[2].client_request_id, manualWrites[1].client_request_id);
  fail = true;
  await handler("handleSubmit", manualContext, true)(event);
  assert.equal(manualWrites.length, 3);
  fail = false;
  const manualScope = { ...scope, resource: "game:11", operation: "possession" };
  await api.prepareCorrection(manualScope, { different: true });
  await handler("handleSubmit", manualContext, true)(event);
  assert.match(message, /explicitly abandon/);
  assert.equal(manualWrites.length, 3, "Edited manual draft cannot silently rotate unresolved identity");
  await api.abandonCorrection(manualScope);
  await handler("handleSubmit", manualContext, true)(event);
  assert.equal(manualWrites.length, 4);
  manualContext.createPossession = async () => { manualContext.correctionVersion.current++; };
  await handler("handleSubmit", manualContext, true)(event);
  assert.equal(values.size, 1, "Late manual response cannot clear persisted intent");
  console.log("Correction intents: persisted remount/reload, playback advance, failures, success/new intent, abandonment, scope isolation, late responses, actual-source addition handlers passed.");
}
main().catch(error => { console.error(error); process.exitCode = 1; });
