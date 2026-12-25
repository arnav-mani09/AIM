const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");
const waitFor = async predicate => {
  const deadline = Date.now() + 5000;
  while (!predicate()) {
    assert.ok(Date.now() < deadline, "Timed out waiting for persisted intent preparation");
    await new Promise(resolve => setImmediate(resolve));
  }
};

const filename = path.resolve(__dirname, "../app/dashboard/games/[gameId]/breakdown/page.tsx");
const sourcePath = process.argv[2] ? path.resolve(process.argv[2]) : filename;
const source = fs.readFileSync(sourcePath, "utf8");
const output = ts.transpileModule(source, {
  fileName: filename,
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
}).outputText;
let owner;
const react = {
  useState(initial) {
    const instance = owner;
    const index = instance.cursor++;
    if (!(index in instance.slots)) instance.slots[index] = typeof initial === "function" ? initial() : initial;
    return [instance.slots[index], (value) => {
      instance.writes = (instance.writes || 0) + 1;
      instance.slots[index] = typeof value === "function" ? value(instance.slots[index]) : value;
    }];
  },
  useRef(initial) { return react.useState(() => ({ current: initial }))[0]; },
  useEffect(effect, deps) {
    const instance = owner;
    const index = instance.cursor++;
    const previous = instance.slots[index];
    if (!previous || deps.some((dep, offset) => !Object.is(dep, previous.deps[offset]))) {
      previous?.cleanup?.();
      instance.slots[index] = { deps };
      instance.effects.push(() => { instance.slots[index].cleanup = effect(); });
    }
  },
};
const element = (type, props, key) => ({ type, props: props ?? {}, key });
const court = () => null;
const router = { push() { throw new Error("Unexpected navigation"); } };
const text = (node) => node == null || typeof node === "boolean" ? "" : Array.isArray(node) ? node.map(text).join("") : typeof node === "object" ? text(node.props.children) : String(node);
function nodes(node, predicate) {
  if (!node || typeof node !== "object") return [];
  if (Array.isArray(node)) return node.flatMap((child) => nodes(child, predicate));
  return [...(predicate(node) ? [node] : []), ...nodes(node.props.children, predicate)];
}
const base = { id: 11, game_id: 7, player_id: 9, player_name: "Shooter", shot_zone: "paint", shot_made: true, outcome: "Original", video_start_second: 12 };
const settle = async () => { for (let turn = 0; turn < 16; turn += 1) await Promise.resolve(); };
const deferred = () => {
  let resolve;
  let reject;
  const promise = new Promise((success, failure) => { resolve = success; reject = failure; });
  return { promise, resolve, reject };
};

async function mount(records, role = "coach", createPlayer = async () => ({ id: 13, name: "New player", jersey_number: "13" }), options = {}) {
  let instance = { slots: [], cursor: 0, effects: [] };
  let scopeKey;
  let route = { teamId: "5", gameId: 7 };
  const calls = [];
  const reads = [];
  const playbackCalls = [];
  const scopeRecords = (team, game) => options.recordsByScope?.[`${team}:${game}`] ?? records;
  const api = {
    fetchTeams: async () => [5, 6].map((id) => ({ team: { id }, role })),
    canManageRoster: (membership) => ["coach", "admin"].includes(membership?.role),
    fetchGame: async (token, team, game) => options.readGame ? options.readGame(token, team, game) : ({ id: game, matchup: "Test game", scheduled_at: "2026-12-10T12:00:00Z",
      primary_upload_id: Object.hasOwn(options, "primaryUploadId") ? options.primaryUploadId : 21 }),
    fetchFilmPlaybackUrl: async (...args) => {
      playbackCalls.push(args);
      return options.readPlayback ? options.readPlayback(playbackCalls.length) : { url: "mock-film-url" };
    },
    createPlayer,
    fetchPlayers: async () => options.readPlayers ? options.readPlayers() : [{ id: 9, name: "Shooter", jersey_number: "9" }, { id: 10, name: "Other", jersey_number: "10" }],
    fetchPossessions: async (token, team, game) => {
      reads.push({ team, game });
      return options.readPossessions ? options.readPossessions(reads.length, team, game) : scopeRecords(team, game);
    },
    fetchShotChart: async () => options.readChart ? options.readChart() : null,
    async updatePossession(token, team, game, id, payload) {
      const serialized = JSON.parse(JSON.stringify(payload));
      calls.push({ method: "PATCH", token, team, game, id, payload: serialized });
      await options.save?.();
      Object.assign(scopeRecords(team, game).find((record) => record.id === id), serialized);
    },
    async createPossession(token, team, game, payload) {
      calls.push({ method: "POST", token, team, game, payload: JSON.parse(JSON.stringify(payload)) });
      await options.save?.();
    },
  };
  const probeModule = { exports: {} };
  vm.runInNewContext(output, {
    crypto: require("node:crypto").webcrypto,
    module: probeModule, exports: probeModule.exports,
    Error,
    window: { localStorage: { getItem: () => "test-token" } },
    require(specifier) {
      if (specifier === "@/lib/correctionIntent") return require("./correction-intent-vm.cjs")();
      if (specifier === "react") return react;
      if (specifier === "react/jsx-runtime") return { jsx: element, jsxs: element, Fragment: "fragment" };
      if (specifier === "next/navigation") return {
        useRouter: () => router,
        useParams: () => ({ gameId: String(route.gameId) }),
        useSearchParams: () => ({ get: () => route.teamId }),
      };
      if (specifier === "next/link") return { default: "a" };
      if (specifier === "@/lib/teamApi") return api;
      if (specifier === "@/lib/dateTime") return { formatLocalDateTime: () => "Test date" };
      if (specifier === "@/components/CourtDiagram") return { CourtDiagram: court };
      if (specifier === "@/components/ShotChart") return { ShotChart: "chart" };
      if (specifier === "@/components/GameFilmStats") return { LinkedGameFilmStats: "linked-film-stats" };
      throw new Error(`Unexpected import: ${specifier}`);
    },
    fetch() { throw new Error("Network forbidden"); },
  }, { filename });
  const render = () => {
    const boundary = probeModule.exports.default();
    if (scopeKey !== boundary.key) {
      for (const slot of instance.slots) slot?.cleanup?.();
      instance = { slots: [], cursor: 0, effects: [] };
      scopeKey = boundary.key;
    }
    owner = instance;
    instance.cursor = 0;
    const tree = boundary.type(boundary.props);
    for (const effect of instance.effects.splice(0)) effect();
    return tree;
  };
  for (let turn = 0; turn < 5; turn += 1) { render(); await settle(); }
  const find = (predicate) => {
    const result = nodes(render(), predicate)[0];
    assert.ok(result, "Expected editor control");
    return result;
  };
  return {
    calls, reads, playbackCalls, render,
    trackWrites() {
      const tracked = instance;
      return () => tracked.writes || 0;
    },
    async navigate(teamId, gameId) {
      route = { teamId, gameId };
      for (let turn = 0; turn < 5; turn += 1) { render(); await settle(); }
    },
    submitHandler() { return find((node) => node.type === "form").props.onSubmit; },
    notesValue() { return find((node) => node.type === "input" && node.props.placeholder === "e.g., catch-and-shoot off screen").props.value; },
    click(label) { find((node) => node.type === "button" && text(node).trim() === label).props.onClick(); },
    edit(index = 0) { nodes(render(), (node) => node.type === "button" && text(node) === "Edit")[index].props.onClick(); },
    zone(zone) { find((node) => node.type === court).props.onSelectZone(zone); },
    notes(value) { find((node) => node.type === "input" && node.props.placeholder === "e.g., catch-and-shoot off screen").props.onChange({ target: { value } }); },
    player(value) { find((node) => node.type === "select").props.onChange({ target: { value } }); },
    time(second) {
      find((node) => node.type === "video").props.ref.current = { currentTime: second };
      find((node) => node.type === "button" && text(node) === "Use current video time").props.onClick();
    },
    rosterField(label, value) { find((node) => node.type === "input" && node.props["aria-label"] === label).props.onChange({ target: { value } }); },
    button(label) { return find((node) => node.type === "button" && text(node).trim() === label); },
    async submit() { await find((node) => node.type === "form").props.onSubmit({ preventDefault() {} }); await settle(); },
  };
}

async function main() {
  let passed = 0;
  let failed = 0;
  async function check(name, run) {
    let timer;
    try {
      const timeout = deferred();
      timer = setTimeout(() => timeout.reject(new Error("Check timed out with unresolved work")), 5000);
      await Promise.race([run(), timeout.promise]);
      passed += 1;
      console.log(`PASS ${name}`);
    }
    catch (error) { failed += 1; console.error(`FAIL ${name}: ${error.message}`); }
    finally { clearTimeout(timer); }
  }
  await check("empty manual chart preserves automatic film navigation and manual logging", async () => {
    const editor = await mount([]);
    const tree = editor.render();
    const navigation = nodes(tree, (node) => node.type === "linked-film-stats")[0];
    assert.equal(navigation.props.gameId, 7);
    assert.equal(navigation.props.teamId, 5);
    assert.equal(navigation.props.token, "test-token");
    assert.match(text(tree), /No manual shots logged yet/);
    assert.ok(editor.submitHandler());
    assert.equal(editor.calls.length, 0);
  });
  for (const state of ["loading", "error"]) {
    await check(`automatic navigation remains mounted during manual ${state}`, async () => {
      const pending = deferred();
      const editor = await mount([], "coach", undefined, {
        readChart: () => state === "loading" ? pending.promise : Promise.reject(new Error("Manual chart unavailable")),
      });
      const tree = editor.render();
      assert.equal(nodes(tree, (node) => node.type === "linked-film-stats").length, 1);
      assert.match(text(tree), state === "loading" ? /Loading game breakdown/ : /Manual chart unavailable/);
      assert.equal(editor.calls.length, 0);
      pending.resolve(null);
      await settle();
    });
  }
  await check("initial breakdown failure offers read-only retry and recovers all data", async () => {
    let attempts = 0;
    const recovery = deferred();
    const editor = await mount([{ ...base }], "coach", undefined, {
      readGame: (token, team, game) => {
        assert.equal(token, "test-token");
        assert.equal(team, 5);
        assert.equal(game, 7);
        attempts += 1;
        return attempts === 1 ? Promise.reject(new Error("Temporary game failure")) : recovery.promise;
      },
    });
    assert.match(text(editor.render()), /Temporary game failure/);
    assert.ok(nodes(editor.render(), (node) => node.props.role === "alert").length);
    editor.click("Retry game breakdown");
    assert.match(text(editor.render()), /Loading game breakdown/);
    assert.doesNotMatch(text(editor.render()), /Temporary game failure/);
    assert.ok(nodes(editor.render(), (node) => node.props.role === "status").length);
    await settle();
    assert.equal(attempts, 2);
    assert.equal(editor.reads.length, 2);
    assert.equal(editor.calls.length, 0, "Recovery must not replay writes");
    recovery.resolve({ id: 7, matchup: "Recovered game", primary_upload_id: null });
    await settle();
    assert.match(text(editor.render()), /Recovered game/);
    editor.edit();
    assert.ok(editor.submitHandler(), "Recovered shots and form must be usable");
  });
  for (const dependency of ["readPlayers", "readPossessions", "readChart"]) {
    await check(`${dependency} failures remain recoverable across repeated retries`, async () => {
      let attempts = 0;
      const editor = await mount([{ ...base }], "coach", undefined, {
        [dependency]: () => {
          attempts += 1;
          if (attempts < 3) throw new Error("Temporary dependency failure");
          return dependency === "readChart" ? null : dependency === "readPlayers"
            ? [{ id: 9, name: "Shooter", jersey_number: "9" }] : [{ ...base }];
        },
      });
      for (let retry = 0; retry < 2; retry += 1) {
        assert.match(text(editor.render()), /Temporary dependency failure/);
        editor.click("Retry game breakdown");
        editor.render();
        await settle();
      }
      assert.equal(attempts, 3);
      assert.match(text(editor.render()), /Test game/);
      assert.doesNotMatch(text(editor.render()), /Temporary dependency failure/);
      editor.edit();
      assert.equal(editor.calls.length, 0);
    });
  }
  for (const outcome of ["success", "failure"]) {
    await check(`abandoned initial load ignores late ${outcome}`, async () => {
      const initial = deferred();
      const editor = await mount([{ ...base }], "coach", undefined, {
        readGame: (token, team, game) => team === 5 ? initial.promise : { id: game, matchup: "Current team", primary_upload_id: null },
      });
      const writes = editor.trackWrites();
      await editor.navigate("6", 8);
      const before = writes();
      if (outcome === "success") initial.resolve({ id: 7, matchup: "Abandoned game" });
      else initial.reject(new Error("Abandoned failure"));
      await settle();
      assert.equal(writes(), before, "Unmounted scope must receive no state updates");
      assert.match(text(editor.render()), /Current team/);
      assert.doesNotMatch(text(editor.render()), /Abandoned/);
    });
  }
  await check("linked film loading is distinct from missing film", async () => {
    const playback = deferred();
    const editor = await mount([{ ...base }], "coach", undefined, { readPlayback: () => playback.promise });
    assert.match(text(editor.render()), /Loading video/);
    assert.doesNotMatch(text(editor.render()), /No film linked/);
    assert.equal(editor.playbackCalls.length, 1);
    playback.resolve({ url: "loaded-film" }); await settle();
    assert.equal(nodes(editor.render(), (node) => node.type === "video")[0].props.src, "loaded-film");
  });
  await check("playback failure retries only the signed URL and preserves edits", async () => {
    const editor = await mount([{ ...base }], "coach", undefined, {
      readPlayback: (count) => count === 1 ? Promise.reject(new Error("Private provider detail")) : { url: "recovered-game-film" },
    });
    assert.match(text(editor.render()), /Video preview could not load/);
    assert.doesNotMatch(text(editor.render()), /No film linked|Private provider detail/);
    editor.edit(); editor.notes("Unsaved notes survive playback recovery");
    const shotReads = editor.reads.length;
    editor.click("Retry video"); editor.render(); await settle();
    assert.equal(editor.playbackCalls.length, 2);
    assert.deepEqual(editor.playbackCalls[1], ["test-token", 5, 21]);
    assert.equal(editor.reads.length, shotReads);
    assert.equal(editor.notesValue(), "Unsaved notes survive playback recovery");
    assert.equal(nodes(editor.render(), (node) => node.type === "video")[0].props.src, "recovered-game-film");
  });
  await check("browser media errors expose playback retry rather than lost film", async () => {
    const editor = await mount([{ ...base }]);
    const video = nodes(editor.render(), (node) => node.type === "video")[0];
    assert.equal(typeof video.props.onError, "function");
    video.props.onError();
    assert.match(text(editor.render()), /Video preview could not load/);
    assert.doesNotMatch(text(editor.render()), /No film linked/);
    editor.click("Retry video"); editor.render(); await settle();
    assert.equal(editor.playbackCalls.length, 2);
    assert.equal(nodes(editor.render(), (node) => node.type === "video").length, 1);
  });
  await check("unlinked games retain manual logging without playback requests", async () => {
    const editor = await mount([{ ...base }], "coach", undefined, { primaryUploadId: null });
    assert.match(text(editor.render()), /No film linked/);
    assert.equal(editor.playbackCalls.length, 0);
    editor.edit(); editor.notes("Manual correction"); await editor.submit();
    assert.equal(editor.calls.length, 1);
  });
  await check("older refresh cannot overwrite newer shot list and chart", async () => {
    const older = deferred();
    const newer = deferred();
    const olderChart = deferred();
    const newerChart = deferred();
    let chartReads = 0;
    const editor = await mount([{ ...base }], "coach", undefined, {
      readPossessions: (count) => count === 1 ? [{ ...base }] : count === 2 ? older.promise : newer.promise,
      readChart: () => ++chartReads === 1 ? null : chartReads === 2 ? olderChart.promise : newerChart.promise,
    });
    editor.edit(); editor.notes("First save"); await editor.submit();
    editor.edit(); editor.notes("Second save"); await editor.submit();
    newer.resolve([{ ...base, outcome: "Newest server snapshot" }]);
    newerChart.resolve({ marker: "newest" });
    await settle();
    assert.match(text(editor.render()), /Newest server snapshot/);
    older.resolve([{ ...base, outcome: "Stale server snapshot" }]);
    olderChart.resolve({ marker: "stale" });
    await settle();
    assert.match(text(editor.render()), /Newest server snapshot/);
    assert.doesNotMatch(text(editor.render()), /Stale server snapshot/);
    assert.equal(nodes(editor.render(), (node) => node.type === "chart")[0].props.data.marker, "newest");
  });
  await check("failed post-save refresh preserves workspace and has a working retry", async () => {
    const unhandled = [];
    const onUnhandled = (error) => unhandled.push(error);
    process.on("unhandledRejection", onUnhandled);
    try {
      const editor = await mount([{ ...base }], "coach", undefined, {
        readPossessions: (count) => {
          if (count === 2) return Promise.reject(new Error("Private server diagnostics"));
          return [{ ...base, outcome: count === 1 ? "Original" : "Refreshed after retry" }];
        },
      });
      editor.edit(); editor.notes("Saved notes"); await editor.submit();
      await new Promise(setImmediate);
      assert.equal(unhandled.length, 0, "Refresh rejection escaped its handler");
      assert.match(text(editor.render()), /Test game/);
      assert.match(text(editor.render()), /Original/);
      assert.match(text(editor.render()), /could not refresh/i);
      assert.doesNotMatch(text(editor.render()), /Private server diagnostics/);
      assert.equal(editor.calls.length, 1);
      editor.click("Retry loading shots"); await settle();
      assert.match(text(editor.render()), /Refreshed after retry/);
      assert.doesNotMatch(text(editor.render()), /could not refresh/i);
      assert.equal(editor.calls.length, 1, "Read retry must not repeat the saved mutation");
    } finally {
      process.removeListener("unhandledRejection", onUnhandled);
    }
  });
  for (const method of ["POST", "PATCH"]) {
    await check(`same-render duplicate ${method} sends only one request`, async () => {
      const save = deferred();
      const editor = await mount([{ ...base, shot_value: null }], "coach", undefined, { save: () => save.promise });
      if (method === "PATCH") editor.edit();
      else { editor.zone("paint"); editor.player("9"); }
      const submit = editor.submitHandler();
      const first = submit({ preventDefault() {} });
      const duplicate = submit({ preventDefault() {} });
      await waitFor(() => editor.calls.length === 1);
      const attempts = editor.calls.length;
      save.resolve();
      await Promise.all([first, duplicate]);
      assert.equal(attempts, 1, `Expected one ${method}, got ${attempts}`);
      assert.equal(editor.calls[0].method, method);
    });
  }
  await check("late successful PATCH preserves newer same-record draft", async () => {
    const save = deferred();
    const editor = await mount([{ ...base, shot_value: null }], "coach", undefined, { save: () => save.promise });
    editor.edit(); editor.notes("Submitted notes");
    const pending = editor.submit();
    editor.notes("Newer notes"); editor.click("3 pt");
    save.resolve(); await pending;
    assert.equal(editor.notesValue(), "Newer notes");
    await editor.submit();
    assert.equal(editor.calls[1].method, "PATCH");
    assert.equal(editor.calls[1].id, 11);
    assert.equal(editor.calls[1].payload.shot_value, 3);
  });
  const changes = [
    ["notes", (editor) => editor.notes("New draft"), { outcome: "New draft" }],
    ["player", (editor) => editor.player("10"), { player_id: 10 }],
    ["result", (editor) => editor.click("Missed"), { shot_made: false }],
    ["same result", (editor) => editor.click("Made"), { shot_made: true }],
    ["2 pt choice", (editor) => editor.click("2 pt"), { shot_value: 2 }],
    ["3 pt choice", (editor) => editor.click("3 pt"), { shot_value: 3 }],
    ["same zone choice", (editor) => editor.zone("paint"), { shot_zone: "paint", shot_value: 2 }],
    ["new zone", (editor) => editor.zone("wing_three_left"), { shot_zone: "wing_three_left", shot_value: 3 }],
    ["timestamp", (editor) => editor.time(64.8), { video_start_second: 64 }],
    ["reopening same record", (editor) => editor.edit(), { outcome: "Original" }],
  ];
  for (const [name, change, expected] of changes) {
    await check(`late save preserves ${name} and releases the lock`, async () => {
      const save = deferred();
      const editor = await mount([{ ...base, shot_value: null }], "coach", undefined, { save: () => save.promise });
      editor.edit();
      const pending = editor.submit();
      change(editor);
      const duplicate = editor.submit();
      const attempts = editor.calls.length;
      const disabled = editor.button("Saving…").props.disabled;
      save.resolve(); await Promise.all([pending, duplicate]);
      assert.equal(attempts, 1, "Rerendered submit must also stay locked");
      assert.equal(disabled, true);
      assert.equal(editor.button("Save changes").props.disabled, false);
      await editor.submit();
      const call = editor.calls[1];
      assert.deepEqual([call.method, call.id], ["PATCH", 11]);
      for (const [field, value] of Object.entries(expected)) assert.equal(call.payload[field], value);
      if (!Object.hasOwn(expected, "shot_value")) assert.equal(Object.hasOwn(call.payload, "shot_value"), false);
    });
  }
  for (const outcome of ["success", "failure"]) {
    for (const next of ["other record", "cancel then manual draft"]) {
      await check(`late ${outcome} cannot replace ${next}`, async () => {
        const save = deferred();
        let attempts = 0;
        const editor = await mount([{ ...base, shot_value: null }, { ...base, id: 12, shot_value: null }], "coach", undefined, {
          save: () => ++attempts === 1 ? save.promise : undefined,
        });
        editor.edit(); editor.notes("Old draft");
        const pending = editor.submit();
        if (next === "other record") editor.edit(1);
        else { editor.click("Cancel edit"); editor.zone("wing_three_left"); editor.player("10"); }
        editor.notes("New draft");
        if (outcome === "success") save.resolve(); else save.reject(new Error("Old save failed"));
        await pending;
        assert.equal(editor.notesValue(), "New draft");
        assert.doesNotMatch(text(editor.render()), /Old save failed/);
        assert.equal(editor.button(next === "other record" ? "Save changes" : "Log shot").props.disabled, false);
        await editor.submit();
        assert.deepEqual([editor.calls[1].method, editor.calls[1].id], next === "other record" ? ["PATCH", 12] : ["POST", undefined]);
        assert.equal(editor.calls[1].payload.outcome, "New draft");
        assert.equal(Object.hasOwn(editor.calls[1].payload, "shot_value"), next !== "other record");
      });
    }
  }
  for (const method of ["POST", "PATCH"]) {
    await check(`failed ${method} retains draft, reports error, and permits retry`, async () => {
      const save = deferred();
      let attempts = 0;
      const editor = await mount([{ ...base, shot_value: null }], "coach", undefined, {
        save: () => ++attempts === 1 ? save.promise : undefined,
      });
      if (method === "PATCH") editor.edit();
      else { editor.zone("paint"); editor.player("9"); }
      editor.notes("Retry me"); editor.click("3 pt");
      const pending = editor.submit();
      await waitFor(() => editor.calls.length === 1);
      save.reject(new Error("Save rejected")); await pending;
      assert.match(text(editor.render()), /Save rejected/);
      assert.equal(editor.notesValue(), "Retry me");
      await editor.submit();
      assert.equal(editor.calls.length, 2);
      assert.deepEqual(editor.calls[1], editor.calls[0]);
      if (method === "POST") assert.match(editor.calls[0].payload.client_request_id, /^[0-9a-f-]{36}$/);
      assert.equal(editor.notesValue(), "");
      assert.doesNotMatch(text(editor.render()), /Save rejected/);
    });
    await check(`late ${method} failure does not label a newer same-record draft as failed`, async () => {
      const save = deferred();
      const editor = await mount([{ ...base, shot_value: null }], "coach", undefined, { save: () => save.promise });
      if (method === "PATCH") editor.edit();
      else { editor.zone("paint"); editor.player("9"); }
      const pending = editor.submit();
      editor.notes("Newer draft");
      await waitFor(() => editor.calls.length === 1);
      save.reject(new Error("Stale failure")); await pending;
      assert.equal(editor.notesValue(), "Newer draft");
      assert.doesNotMatch(text(editor.render()), /Stale failure/);
      assert.equal(editor.button(method === "PATCH" ? "Save changes" : "Log shot").props.disabled, false);
    });
  }
  await check("late POST success preserves a newer manual draft", async () => {
    const save = deferred();
    const editor = await mount([], "coach", undefined, { save: () => save.promise });
    editor.zone("paint"); editor.player("9");
    const pending = editor.submit();
    editor.zone("wing_three_left"); editor.notes("Next shot");
    save.resolve(); await pending;
    assert.equal(editor.notesValue(), "Next shot");
    await editor.submit();
    assert.equal(editor.calls[1].method, "POST");
    assert.equal(editor.calls[1].payload.shot_value, 3);
    assert.equal(editor.notesValue(), "");
  });
  for (const selection of ["existing player", "new player"]) {
    await check(`late save preserves roster-driven selection of ${selection}`, async () => {
      const save = deferred();
      const playerSave = deferred();
      const editor = await mount([{ ...base, shot_value: null }], "coach", () => playerSave.promise, { save: () => save.promise });
      editor.edit();
      const pending = editor.submit();
      editor.rosterField("Player name", selection === "existing player" ? "Other" : "New player");
      editor.rosterField("Jersey number", selection === "existing player" ? "10" : "13");
      const adding = editor.button("Add player").props.onClick();
      playerSave.resolve({ id: 13, name: "New player", jersey_number: "13" });
      await adding;
      save.resolve(); await pending;
      await editor.submit();
      assert.equal(editor.calls[1].method, "PATCH");
      assert.equal(editor.calls[1].payload.player_id, selection === "existing player" ? 10 : 13);
      assert.equal(Object.hasOwn(editor.calls[1].payload, "shot_value"), false);
    });
  }
  for (const [team, game] of [["6", 7], ["5", 8]]) {
    for (const outcome of ["success", "failure"]) {
      await check(`late ${outcome} stays isolated after navigation to ${team}:${game}`, async () => {
        const oldSave = deferred();
        const newSave = deferred();
        let attempts = 0;
        const nextRecord = { ...base, game_id: game, shot_value: null, outcome: "Other scope" };
        const editor = await mount([{ ...base, shot_value: null }], "coach", undefined, {
          save: () => ++attempts === 1 ? oldSave.promise : newSave.promise,
          recordsByScope: { [`${team}:${game}`]: [nextRecord] },
        });
        editor.edit(); editor.notes("Old scope");
        const oldPending = editor.submit();
        await editor.navigate(team, game);
        assert.equal(editor.notesValue(), "");
        editor.edit(); editor.notes("New scope submitted");
        const newPending = editor.submit();
        assert.equal(editor.calls.length, 2, "Old component's lock must not block new scope");
        assert.deepEqual(editor.calls.map((call) => [call.team, call.game]), [[5, 7], [Number(team), game]]);
        editor.notes("New scope unsaved"); editor.click("3 pt");
        const readsBefore = editor.reads.length;
        if (outcome === "success") oldSave.resolve(); else oldSave.reject(new Error("Other scope failed"));
        await oldPending;
        assert.equal(editor.notesValue(), "New scope unsaved");
        assert.equal(editor.button("Saving…").props.disabled, true);
        assert.doesNotMatch(text(editor.render()), /Other scope failed/);
        assert.deepEqual(editor.reads.slice(readsBefore), [], "Abandoned scopes must not refresh after a late save");
        newSave.resolve(); await newPending;
        assert.equal(editor.notesValue(), "New scope unsaved");
        await editor.submit();
        assert.equal(editor.calls[2].payload.shot_value, 3);
        assert.deepEqual([editor.calls[2].team, editor.calls[2].game], [Number(team), game]);
      });
    }
  }
  for (const value of [null, undefined, 0, 1, 4, -1, 2, 3]) {
    await check(`unrelated edits preserve ${String(value)} and omit shot_value`, async () => {
      const record = { ...base, shot_value: value };
      const editor = await mount([record]);
      editor.edit();
      editor.notes("Changed notes");
      editor.player("10");
      editor.click("Missed");
      editor.time(45.9);
      await editor.submit();
      assert.equal(editor.calls.length, 1);
      const call = editor.calls[0];
      assert.equal(record.shot_value, value, `Unrelated edit changed ${String(value)} to ${String(record.shot_value)}`);
      assert.equal(Object.hasOwn(call.payload, "shot_value"), false);
      assert.deepEqual([call.method, call.token, call.team, call.game, call.id], ["PATCH", "test-token", 5, 7, 11]);
      assert.equal(record.outcome, "Changed notes");
      assert.equal(record.player_id, 10);
      assert.equal(record.shot_made, false);
      assert.equal(record.video_start_second, 45);
    });
  }
  for (const initial of [null, undefined, 1, 2, 3]) {
    for (const [choice, expected] of [["2 pt", 2], ["3 pt", 3], ["paint", 2], ["wing_three_left", 3]]) {
      await check(`deliberate ${choice} replaces ${String(initial)}`, async () => {
        const record = { ...base, shot_value: initial };
        const editor = await mount([record]);
        editor.edit();
        if (choice.endsWith("pt")) editor.click(choice); else editor.zone(choice);
        await editor.submit();
        assert.equal(editor.calls[0].payload.shot_value, expected);
        assert.equal(record.shot_value, expected);
      });
    }
  }
  await check("existing missing zone/player does not force classification", async () => {
    const editor = await mount([{ ...base, shot_value: null, shot_zone: null, player_id: null }]);
    editor.edit();
    editor.notes("Notes only");
    await editor.submit();
    assert.equal(editor.calls.length, 1);
    for (const field of ["shot_value", "shot_zone", "player_id"]) assert.equal(Object.hasOwn(editor.calls[0].payload, field), false);
  });
  await check("switching edits clears deliberate value intent", async () => {
    const editor = await mount([{ ...base, shot_value: 2 }, { ...base, id: 12, shot_value: null }]);
    editor.edit(); editor.click("3 pt"); editor.edit(1);
    await editor.submit();
    assert.equal(editor.calls[0].id, 12);
    assert.equal(Object.hasOwn(editor.calls[0].payload, "shot_value"), false);
  });
  await check("cancel and successful save restore manual logging behavior", async () => {
    const editor = await mount([{ ...base, shot_value: null }]);
    editor.edit(); editor.click("3 pt"); editor.click("Cancel edit");
    await editor.submit();
    assert.equal(editor.calls.length, 0);
    editor.zone("paint");
    await editor.submit();
    assert.equal(editor.calls.length, 0);
    editor.player("9");
    await editor.submit();
    assert.equal(editor.calls[0].method, "POST");
    assert.equal(editor.calls[0].payload.shot_value, 2);
    editor.zone("top_of_key_three"); editor.player("9");
    await editor.submit();
    assert.equal(editor.calls[1].payload.shot_value, 3);
    editor.edit(); await editor.submit();
    assert.equal(Object.hasOwn(editor.calls[2].payload, "shot_value"), false);
  });
  for (const value of [null, undefined, 1]) {
    await check(`unknown/unsupported ${String(value)} is visible without selecting a value`, async () => {
      const editor = await mount([{ ...base, shot_value: value }]);
      editor.edit();
      const tree = editor.render();
      assert.match(text(tree), value == null ? /Unknown/ : /Unsupported/);
      const buttons = nodes(tree, (node) => node.type === "button" && ["2 pt", "3 pt"].includes(text(node)));
      assert.ok(buttons.every((button) => !button.props.className.includes("bg-accent")));
    });
  }
  await check("read-only roster permissions still allow editing existing shots", async () => {
    const editor = await mount([{ ...base, shot_value: null }], "viewer");
    assert.match(text(editor.render()), /Roster is read-only/);
    assert.equal(nodes(editor.render(), (node) => node.type === "button" && text(node) === "Add player").length, 0);
    editor.edit(); editor.notes("Viewer notes"); await editor.submit();
    assert.equal(Object.hasOwn(editor.calls[0].payload, "shot_value"), false);
  });
  await check("roster save lock still prevents duplicate in-flight creation", async () => {
    let finish;
    let attempts = 0;
    const editor = await mount([{ ...base, shot_value: null }], "coach", () => {
      attempts += 1;
      return new Promise((resolve) => { finish = resolve; });
    });
    editor.rosterField("Player name", "New player"); editor.rosterField("Jersey number", "13");
    const add = editor.button("Add player").props.onClick;
    const pending = add();
    await add();
    assert.equal(attempts, 1);
    assert.equal(nodes(editor.render(), (node) => node.type === "fieldset")[0].props.disabled, true);
    finish({ id: 13, name: "New player", jersey_number: "13" });
    await pending;
    assert.equal(nodes(editor.render(), (node) => node.type === "fieldset")[0].props.disabled, false);
  });
  console.log(`\n${passed} possession-value checks passed (actual TSX; mocked React/API; no network).`);
  assert.equal(failed, 0, `${failed} possession-value checks failed`);
}

main().catch((error) => { console.error(error); process.exitCode = 1; });
