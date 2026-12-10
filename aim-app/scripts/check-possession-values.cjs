const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");

const filename = path.resolve(__dirname, "../app/dashboard/games/[gameId]/breakdown/page.tsx");
const sourcePath = process.argv[2] ? path.resolve(process.argv[2]) : filename;
const source = fs.readFileSync(sourcePath, "utf8");
const output = ts.transpileModule(`${source}\nexport { GameBreakdown };`, {
  fileName: filename,
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
}).outputText;
let owner;
const react = {
  useState(initial) {
    const instance = owner;
    const index = instance.cursor++;
    if (!(index in instance.slots)) instance.slots[index] = typeof initial === "function" ? initial() : initial;
    return [instance.slots[index], (value) => { instance.slots[index] = typeof value === "function" ? value(instance.slots[index]) : value; }];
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
const element = (type, props) => ({ type, props: props ?? {} });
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

async function mount(records, role = "coach", createPlayer = async () => ({ id: 13, name: "New player", jersey_number: "13" })) {
  const instance = { slots: [], cursor: 0, effects: [] };
  const calls = [];
  const api = {
    fetchTeams: async () => [{ team: { id: 5 }, role }],
    canManageRoster: (membership) => ["coach", "admin"].includes(membership?.role),
    fetchGame: async () => ({ id: 7, matchup: "Test game", scheduled_at: "2026-12-10T12:00:00Z", primary_upload_id: 21 }),
    fetchFilmPlaybackUrl: async () => ({ url: "mock-film-url" }),
    createPlayer,
    fetchPlayers: async () => [{ id: 9, name: "Shooter" }, { id: 10, name: "Other" }],
    fetchPossessions: async () => records,
    fetchShotChart: async () => null,
    async updatePossession(token, team, game, id, payload) {
      const serialized = JSON.parse(JSON.stringify(payload));
      calls.push({ method: "PATCH", token, team, game, id, payload: serialized });
      Object.assign(records.find((record) => record.id === id), serialized);
    },
    async createPossession(token, team, game, payload) {
      calls.push({ method: "POST", token, team, game, payload: JSON.parse(JSON.stringify(payload)) });
    },
  };
  const probeModule = { exports: {} };
  vm.runInNewContext(output, {
    module: probeModule, exports: probeModule.exports,
    window: { localStorage: { getItem: () => "test-token" } },
    require(specifier) {
      if (specifier === "react") return react;
      if (specifier === "react/jsx-runtime") return { jsx: element, jsxs: element, Fragment: "fragment" };
      if (specifier === "next/navigation") return { useRouter: () => router };
      if (specifier === "next/link") return { default: "a" };
      if (specifier === "@/lib/teamApi") return api;
      if (specifier === "@/lib/dateTime") return { formatLocalDateTime: () => "Test date" };
      if (specifier === "@/components/CourtDiagram") return { CourtDiagram: court };
      if (specifier === "@/components/ShotChart") return { ShotChart: "chart" };
      throw new Error(`Unexpected import: ${specifier}`);
    },
    fetch() { throw new Error("Network forbidden"); },
  }, { filename });
  const render = () => {
    owner = instance;
    instance.cursor = 0;
    const tree = probeModule.exports.GameBreakdown({ teamId: "5", gameId: 7 });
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
    calls, render,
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
  async function check(name, run) { await run(); passed += 1; console.log(`PASS ${name}`); }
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
}

main().catch((error) => { console.error(error); process.exitCode = 1; });
