const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");

const root = path.resolve(__dirname, "..");
const cache = new Map();
const timers = new Map();
let nextTimer = 0;
let hooks;
let transport = () => { throw new Error("Unexpected request; network is disabled in this probe"); };
let passed = 0;
const check = (name, run) => {
  run();
  passed += 1;
  console.log(`PASS ${name}`);
};
const react = {
  useState(initial) {
    const owner = hooks;
    const index = owner.cursor++;
    if (!(index in owner.slots)) owner.slots[index] = typeof initial === "function" ? initial() : initial;
    return [owner.slots[index], (value) => {
      owner.slots[index] = typeof value === "function" ? value(owner.slots[index]) : value;
    }];
  },
  useMemo: (calculate) => calculate(),
  useCallback: (callback) => callback,
  useId: () => "offline-tip",
  useRef(initial) {
    return react.useState(() => ({ current: initial }))[0];
  },
  useEffect(effect, deps) {
    const owner = hooks;
    const index = owner.cursor++;
    const previous = owner.slots[index];
    if (!previous || deps.some((dep, offset) => !Object.is(dep, previous.deps[offset]))) {
      previous?.cleanup?.();
      owner.slots[index] = { deps };
      owner.effects.push(() => { owner.slots[index].cleanup = effect(); });
    }
  },
};

function load(relative) {
  let filename = path.resolve(root, relative);
  if (!path.extname(filename)) filename += fs.existsSync(`${filename}.ts`) ? ".ts" : ".tsx";
  if (cache.has(filename)) return cache.get(filename).exports;
  const probeModule = { exports: {} };
  cache.set(filename, probeModule);
  let source = fs.readFileSync(filename, "utf8");
  if (filename.endsWith("/review/page.tsx")) source += "\nexport const __probe = { ShotEditor, ReviewScope };\n";
  const output = ts.transpileModule(source, { compilerOptions: {
    target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX,
    esModuleInterop: true,
  }, fileName: filename }).outputText;
  const localRequire = (specifier) => {
    if (specifier === "react") return react;
    if (specifier === "next/link") return { __esModule: true, default: "a" };
    if (specifier === "next/navigation") return {};
    if (specifier.startsWith("@/")) return load(specifier.slice(2));
    if (specifier.startsWith(".")) return load(path.relative(root, path.resolve(path.dirname(filename), specifier)));
    return require(specifier);
  };
  vm.runInNewContext(output, {
    module: probeModule, exports: probeModule.exports, require: localRequire, console,
    AbortController, DOMException, clearTimeout,
    process: { env: { NODE_ENV: "production" } },
    fetch: (...args) => transport(...args),
    setTimeout: (callback) => setTimeout(callback, 0),
    window: {
      setTimeout(callback) { const id = ++nextTimer; timers.set(id, callback); return id; },
      clearTimeout: (id) => timers.delete(id),
    },
  }, { filename });
  return probeModule.exports;
}

function mount(component) {
  const owner = { slots: [], cursor: 0, effects: [] };
  return {
    render(props) {
      hooks = owner;
      owner.cursor = 0;
      const tree = component(props);
      for (const effect of owner.effects.splice(0)) effect();
      return tree;
    },
    unmount() { for (const slot of owner.slots) slot?.cleanup?.(); },
  };
}

function expand(node) {
  if (Array.isArray(node)) return node.flatMap(expand);
  if (node == null || typeof node === "boolean") return [];
  if (typeof node !== "object") return [String(node)];
  if (typeof node.type === "function") return expand(node.type(node.props));
  return [{ ...node, children: expand(node.props.children) }];
}
const text = (nodes) => nodes.map((node) => typeof node === "string" ? node : text(node.children)).join(" ");
const nodesOf = (nodes, type) => nodes.flatMap((node) => typeof node === "string" ? [] : [
  ...(node.type === type ? [node] : []), ...nodesOf(node.children, type),
]);
const settle = async () => { for (let turn = 0; turn < 12; turn += 1) await Promise.resolve(); };
const flushTimers = () => { for (const [id, callback] of timers) { timers.delete(id); callback(); } };
const response = (data) => ({ ok: true, status: 200, json: async () => data });
const plain = (value) => JSON.parse(JSON.stringify(value));

async function main() {
  const api = load("lib/reviewApi.ts");
  const insights = load("lib/insightsApi.ts");
  const season = load("lib/seasonApi.ts");
  const shot = (shot_type, made, extra = {}) => ({
    id: 1, type: "shot", t: 10, team: "valley", shot_type, made,
    point_value_source: "model", confidence: 0.9, player_number: null, status: "draft", ...extra,
  });
  const line = (events, ready = true) => api.boxScore(events, [], false, ready).valley;
  const mixed = [shot("fg2", true), shot("fg3", true), shot("ft", true), shot("fg_unknown", true), shot("fg_unknown", false)];
  check("mixed unknown outcomes retain FGM/FGA and known subtotal without a final score", () => {
    const result = line(mixed);
    assert.deepEqual([result.fgm, result.fga, result.pts, result.pts_known, result.fg_unknown_a, result.fg_unknown_m], [3, 4, null, 6, 2, 1]);
    assert.equal(result.point_coverage, "partial");
    assert.equal(result.fg_value_coverage, "partial");
    assert.match(api.pointText(result), /Unavailable \(6 known points\)/);
    assert.equal(api.pointsPerGame(result, 2), "Unavailable");
    assert.equal(api.threePct(result), "Unavailable");
  });
  check("unknown miss preserves exact zero points, but not classified-attempt coverage", () => {
    const result = line([shot("fg_unknown", false)]);
    assert.equal(result.pts, 0);
    assert.equal(result.point_coverage, "complete");
    assert.equal(result.fg_value_coverage, "unavailable");
    assert.equal(api.pointText(result), "0");
  });
  check("all unknown makes, ready-empty, pending and failed semantics stay distinct", () => {
    assert.equal(line([shot("fg_unknown", true)]).point_coverage, "unavailable");
    assert.equal(line([]).pts, 0);
    assert.equal(line([], false).pts, null);
    assert.equal(line([], false).pts_known, undefined);
    assert.equal(api.normalizeLine(line([]), false).fg_value_coverage, "unavailable");
    assert.equal(api.pointText({ pts: null, point_coverage: "complete" }), "Unavailable");
  });
  check("all four provenance sources and omitted source are handled without inferring twos", () => {
    for (const source of ["model", "manual", "legacy_unresolved", null, undefined]) {
      const result = line([shot("fg2", true, { point_value_source: source, status: "confirmed" })]);
      assert.equal(result.pts, ["model", "manual"].includes(source) ? 2 : null);
      assert.equal(api.normalizeShot(shot("ft", true, { point_value_source: source })).shot_type, "ft");
    }
    assert.equal(line([shot("fg3", true, { point_value_source: null })]).fg2a, 0);
    assert.equal(api.normalizeShot(shot("fg_unknown", true, { zone: "rim" })).zone, null);
  });
  check("deletion/restoration, side separation and play coverage remain independent", () => {
    const deleted = shot("fg_unknown", true, { status: "deleted" });
    assert.equal(line([deleted]).pts, 0);
    assert.equal(line([{ ...deleted, status: "fixed" }]).pts, null);
    const score = api.boxScore(mixed, [{ id: 9, type: "oreb", team: "valley", t: 1, status: "fixed" }], { rebounds: "partial", turnovers: "unavailable" });
    assert.equal(score.valley.reb, 1);
    assert.equal(score.valley.to, null);
    assert.equal(score.opponent.pts, 0);
  });
  check("legacy aggregate guard does not invent classified zeros or point totals", () => {
    const old = api.normalizeLine({ fgm: 2, fga: 4, fg3m: 1, fg3a: 2, ftm: 1, fta: 2, pts: 6 });
    assert.equal(old.pts, null);
    assert.equal(old.pts_known, undefined);
    assert.equal(old.fg3a, undefined);
    assert.equal(api.classifiedThreeText(old), "Unavailable");
  });

  const review = load("app/dashboard/film/[uploadId]/review/page.tsx").__probe;
  const patches = [];
  const editor = mount(review.ShotEditor);
  const editorTree = expand(editor.render({ event: shot("fg2", true), onFix: (patch) => patches.push(plain(patch)), onConfirm() {}, onDelete() {}, onReplay() {} }));
  const buttons = nodesOf(editorTree, "button");
  for (const label of ["Make", "Miss", "Valley", "Opponent", "2"]) {
    buttons.find((button) => text(button.children).trim() === label).props.onClick();
  }
  check("actual ShotEditor unrelated buttons omit kind; deliberate same-kind choice includes it", () => {
    assert.deepEqual(patches, [{ made: true }, { made: false }, { team: "valley" }, { team: "opponent" }, { shot_type: "fg2" }]);
  });
  for (const patch of [{ made: false }, { team: "opponent" }, { status: "confirmed" }, { status: "deleted" }, { status: "fixed" }, { shot_type: "fg2" }]) {
    let sent;
    transport = async (url, init) => { sent = JSON.parse(init.body); return response(shot("fg_unknown", true)); };
    await api.patchReviewEvent("token", 4, 7, 1, patch);
    check(`PATCH serializes only the deliberate ${Object.keys(patch).join(",")} fields`, () => assert.deepEqual(sent, patch));
  }
  const mock = load("lib/reviewMock.ts");
  const created = await mock.mockAddShot({ t: 1, team: "valley", shot_type: "fg_unknown", made: true });
  const unrelated = await mock.mockPatchEvent(created.id, { made: false, status: "confirmed" });
  check("mock status/outcome changes never classify an unknown shot", () => {
    assert.equal(unrelated.point_value_source, "manual");
    assert.equal(unrelated.shot_type, "fg_unknown");
    assert.equal(line([unrelated]).fg_unknown_a, 1);
  });
  const changed = await mock.mockPatchEvent(created.id, { shot_type: "fg2" });
  check("mock explicit kind edits return manual provenance", () => {
    assert.equal(changed.point_value_source, "manual");
    assert.equal(changed.shot_type, "fg2");
  });
  const sameKind = await mock.mockPatchEvent(1, { shot_type: "fg2" });
  check("mock explicit same-kind edit promotes model provenance to manual", () => assert.equal(sameKind.point_value_source, "manual"));

  const unknownZone = { zone: "fg_unknown", label: "FG — value unavailable", attempts: 2, makes: 1, fg_pct: 50, share: 50,
    points: null, points_known: 0, fg_unknown_a: 2, fg_unknown_m: 1, point_coverage: "unavailable", fg_value_coverage: "unavailable", small_sample: true };
  const team = { ...line(mixed), games: 2, fg_pct: 100, ft_pct: 100, fg3_pct: null, efg_pct: null, ts_pct: null,
    pts_per_game: null, ft_rate: 0.25, fg3a_rate: null, small_sample: true, zones: [unknownZone], lines: ["Recorded events only"],
    point_coverage_games: { complete: 1, partial: 1, unavailable: 0 }, fg_value_coverage_games: { complete: 1, partial: 1, unavailable: 0 } };
  const payload = (value = team) => ({ games: [{ upload_id: 7 }], skipped: 0, teams: { valley: value, opponent: value }, coming_soon: [] });
  transport = async () => response(payload());
  const report = await insights.fetchInsights("token", 4, [7]);
  check("actual insights adapter preserves nullable totals, fg2 counts, unknown zones and cohort counts", () => {
    assert.equal(report.teams.valley.pts, null);
    assert.equal(report.teams.valley.fg2m, 1);
    assert.equal(report.teams.valley.zones[0].zone, "fg_unknown");
    assert.equal(report.teams.valley.point_coverage_games.partial, 1);
  });
  transport = async () => response(payload({ ...team, ...line([shot("fg2", true), shot("fg_unknown", false)]), efg_pct: 50, ts_pct: 50, fg3_pct: 0, fg3a_rate: 0 }));
  const missReport = await insights.fetchInsights("token", 4);
  check("unknown misses retain eFG and TS but suppress 3PT% and 3PA share", () => {
    assert.equal(missReport.teams.valley.efg_pct, 50);
    assert.equal(missReport.teams.valley.ts_pct, 50);
    assert.equal(missReport.teams.valley.fg3_pct, null);
    assert.equal(missReport.teams.valley.fg3a_rate, null);
  });
  transport = async () => response(payload({ ...team, point_coverage: undefined, fg_value_coverage: undefined, pts: 100, pts_per_game: 50, efg_pct: 50, zones: [unknownZone] }));
  const legacy = await insights.fetchInsights("token", 4);
  check("legacy insights cannot leak scoring prose, dependent rates or fabricated zones", () => {
    assert.equal(legacy.teams.valley.pts, null);
    assert.equal(legacy.teams.valley.pts_per_game, null);
    assert.equal(legacy.teams.valley.efg_pct, null);
    assert.equal(legacy.teams.valley.zones.length, 0);
    assert.equal(legacy.teams.valley.lines.length, 0);
  });
  transport = async () => response(payload({ ...team, games: 0, pts: 0, pts_per_game: 0, efg_pct: 0, ts_pct: 0 }));
  const noReady = await insights.fetchInsights("token", 4);
  check("no-ready insights suppress totals, subtotals, dependent rates, zones and prose", () => {
    const result = noReady.teams.valley;
    assert.equal(result.pts, null);
    assert.equal(result.pts_known, undefined);
    assert.equal(result.pts_per_game, null);
    assert.equal(result.efg_pct, null);
    assert.equal(result.ts_pct, null);
    assert.equal(result.zones.length, 0);
    assert.equal(result.lines.length, 0);
  });
  for (const status of ["pending", "failed"]) {
    transport = async () => response({ status, events: [], box_score: { valley: line([]), opponent: line([]) } });
    const result = await api.fetchReviewEvents("token", 4, 7);
    check(`${status} review reads preserve explicit retained complete coverage, including zero`, () => {
      assert.equal(result.box_score.valley.pts, 0);
      assert.equal(result.box_score.valley.pts_known, 0);
      assert.equal(result.box_score.valley.fg_value_coverage, "complete");
    });
    transport = async () => response({ status, events: [], box_score: { valley: { fgm: 0, fga: 0, pts: null }, opponent: { fgm: 0, fga: 0, pts: null } } });
    const absent = await api.fetchReviewEvents("token", 4, 7);
    check(`${status} review reads keep genuinely absent point availability unavailable`, () => {
      assert.equal(absent.box_score.valley.pts, null);
      assert.equal(absent.box_score.valley.pts_known, undefined);
      assert.equal(absent.box_score.valley.fg_value_coverage, "unavailable");
    });
    transport = async () => response({ status, events: [], box_score: null });
    const missing = await api.fetchReviewEvents("token", 4, 7);
    check(`${status} review reads never fabricate a missing box score`, () => {
      assert.equal(missing.box_score, null);
    });
  }
  transport = async () => response({ games: [], totals: { valley: line([]), opponent: line([]) }, pending: 1, shots: [] });
  const emptySeason = await season.fetchSeason("token", 4);
  check("no-ready season never presents a zero-point season", () => assert.equal(emptySeason.totals.valley.pts, null));
  transport = async () => response({ games: [{ upload_id: 7, box_score: { valley: line(mixed), opponent: line([]) } }], totals: { valley: line(mixed), opponent: line([]) }, pending: 0, shots: [shot("fg2", true, { point_value_source: null, upload_id: 7 })] });
  const mixedSeason = await season.fetchSeason("token", 4);
  check("season adapter preserves known subtotal, unknown totals and shot upload scope", () => {
    assert.equal(mixedSeason.totals.valley.pts_known, 6);
    assert.equal(mixedSeason.totals.valley.pts, null);
    assert.equal(mixedSeason.shots[0].shot_type, "fg_unknown");
    assert.equal(mixedSeason.shots[0].upload_id, 7);
  });

  const panel = load("components/InsightsPanel.tsx");
  const chart = mount(load("components/FilmShotChart.tsx").FilmShotChart);
  const chartTree = expand(chart.render({ events: [shot("fg_unknown", true, { id: 1, x: 2, y: 4 }), shot("fg_unknown", false, { id: 2 }), shot("fg2", true, { id: 3 })], onPick() {} }));
  check("actual chart keeps located unknown dots and all unlocated attempts in separate value/location rows", () => {
    assert.equal(nodesOf(chartTree, "g").filter((node) => node.props.role === "button").length, 1);
    assert.match(text(chartTree), /FG — value unavailable \(with or without a spot\) 1\/2/);
    assert.match(text(chartTree), /Classified FG — no spot 1\/1/);
    assert.equal(nodesOf(chartTree, "circle").filter((node) => node.props.strokeDasharray).length, 1);
  });
  check("actual shared insights components render unknown zones and known-subtotal labels without null coercion", () => {
    const output = text(expand([panel.StatTiles({ team }), panel.ZoneTable({ zones: [unknownZone] })]));
    assert.match(output, /Unavailable/);
    assert.match(output, /6 known points/);
    assert.match(output, /all recorded FG attempts/);
    assert.doesNotMatch(output, /NaN|undefined|\bnull\b/);
  });

  const game = mount(load("components/GameInsights.tsx").GameInsights);
  const props = { token: "token", teamId: 4, uploadId: 7, version: "a" };
  transport = async () => response(payload());
  game.render(props);
  flushTimers();
  await settle();
  check("actual GameInsights displays unknown-value counts and per-coverage game cohorts", () => {
    const output = text(expand(game.render(props)));
    assert.match(output, /Point games: 1 complete \/ 1 partial/);
    assert.match(output, /1 made \/ 2 attempted FG/);
    assert.match(output, /6 known points/);
  });
  let resolveOld;
  transport = () => new Promise((resolve) => { resolveOld = resolve; });
  game.render({ ...props, version: "b" });
  flushTimers();
  const next = { ...props, token: "other-token", teamId: 8, uploadId: 12, version: "c" };
  const nextTree = game.render(next);
  check("GameInsights hides prior resource data immediately on scope changes", () => assert.doesNotMatch(text(expand(nextTree)), /6 known points/));
  resolveOld(response(payload({ ...team, pts_known: 999 })));
  await settle();
  check("GameInsights rejects abandoned late responses", () => assert.doesNotMatch(text(expand(game.render(next))), /999/));
  game.unmount();

  const source = fs.readFileSync(path.join(root, "app/dashboard/film/[uploadId]/review/page.tsx"), "utf8");
  check("actual review source retains scope, write, keyboard and explicit-kind safeguards", () => {
    for (const safeguard of ["key={JSON.stringify([params.uploadId, teamParam, mockOnly])}", "if (!token || savingRef.current || data?.status !== \"ready\") return false;", "version !== loadVersionRef.current", "e.defaultPrevented || e.isComposing", "e.metaKey || e.ctrlKey || e.altKey", "[contenteditable]", "e.repeat", "{ ...patch, status: \"fixed\" }", "shot_type: \"fg_unknown\"", "update(selected, { status:"]) assert.ok(source.includes(safeguard), safeguard);
    assert.doesNotMatch(source, /update\(selected,\s*\{\s*\.\.\.selected/);
    assert.doesNotMatch(source, /onFix\(\{\s*\.\.\.event/);
  });
  console.log(`\n${passed} offline actual-source checks passed. No browser, network, inference or backend writes.`);
}

main().catch((error) => { console.error(error); process.exitCode = 1; });
