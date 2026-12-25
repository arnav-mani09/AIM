const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");

const timers = new Map();
const calls = [];
let nextTimer = 0;
let respond;
const modules = new Map();
function load(relative, overrides = {}, suffix = "") {
  const filename = path.resolve(__dirname, "..", relative);
  if (!suffix && modules.has(filename)) return modules.get(filename);
  const subject = { exports: {} };
  const source = fs.readFileSync(filename, "utf8") + suffix;
  const output = ts.transpileModule(source, {
    compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
  }).outputText;
  vm.runInNewContext(output, {
    module: subject, exports: subject.exports, process, Error, DOMException, AbortController,
    setTimeout(callback, delay) {
      assert.equal(delay, 30_000);
      timers.set(++nextTimer, callback);
      return nextTimer;
    },
    clearTimeout: (id) => timers.delete(id),
    fetch: (...args) => { calls.push(args); return respond(...args); },
    require(specifier) {
      if (specifier in overrides) return overrides[specifier];
      if (specifier.startsWith(".")) return load(path.relative(path.resolve(__dirname, ".."), path.resolve(path.dirname(filename), `${specifier}.ts`)));
      throw new Error(`Unexpected import ${specifier}`);
    },
  }, { filename });
  if (!suffix) modules.set(filename, subject.exports);
  return subject.exports;
}
const season = load("lib/seasonApi.ts");
const insights = load("lib/insightsApi.ts");
const chat = load("lib/chatApi.ts");
const never = () => new Promise(() => {});
const flush = async () => { for (let step = 0; step < 20; step++) await Promise.resolve(); };
function expire() {
  assert.ok(timers.size > 0);
  for (const callback of [...timers.values()]) callback();
}

async function checkApis() {
  const endpoints = [
    () => season.fetchSeason("token-a", 7),
    () => insights.fetchInsights("token-a", 7, [12, 19]),
    () => chat.askChat("token-a", 7, [{ role: "user", content: "Score?" }], 12),
  ];
  for (const invoke of endpoints) {
    for (const bodyStalled of [false, true]) {
      respond = bodyStalled ? async () => ({ ok: true, json: never }) : never;
      const before = calls.length;
      const pending = invoke();
      const rejected = assert.rejects(pending, /took too long/);
      await flush();
      expire();
      await rejected;
      assert.equal(calls.length, before + 1, "Never auto-replay a request, especially chat POST");
      assert.equal(calls.at(-1)[1].signal.aborted, true);
      assert.equal(timers.size, 0);
    }
  }
  assert.match(calls[2][0], /teams\/7\/insights\?upload_ids=12&upload_ids=19$/);
  assert.equal(calls.at(-1)[1].method, "POST");
  assert.equal(JSON.parse(calls.at(-1)[1].body).upload_id, 12);

  respond = never;
  const controller = new AbortController();
  const pending = chat.askChat("token-a", 7, [], 12, controller.signal);
  const rejected = assert.rejects(pending, { name: "AbortError" });
  controller.abort();
  await rejected;
  assert.equal(timers.size, 0);
  const before = calls.length;
  await assert.rejects(chat.askChat("token-a", 8, [], 19, controller.signal), { name: "AbortError" });
  assert.equal(calls.length, before, "Pre-cancelled scope must not send a POST");

  respond = async () => ({ ok: false, json: async () => ({ detail: "Not authorized" }) });
  await assert.rejects(season.fetchSeason("token-b", 8), /Not authorized/);
  respond = async () => ({ ok: false, json: async () => ({ detail: [{ msg: "invalid" }] }) });
  await assert.rejects(insights.fetchInsights("token-b", 8), /Couldn't load the insights/);
  respond = async () => ({ ok: true, json: async () => { throw new SyntaxError("Bad JSON"); } });
  await assert.rejects(chat.askChat("token-b", 8, []), /couldn't answer/);

  const line = { pts: 99, point_coverage: "partial", fg_value_coverage: "partial", games: 1, zones: [], lines: ["Unverified claim"] };
  respond = async () => ({ ok: true, json: async () => ({ games: [{ box_score: { valley: line, opponent: line } }], totals: { valley: line, opponent: line }, shots: [], pending: 2 }) });
  const summary = await season.fetchSeason("token-b", 8);
  assert.equal(summary.pending, 2);
  assert.equal(summary.totals.valley.pts, null, "Partial scores must remain unknown");
  respond = async () => ({ ok: true, json: async () => ({ games: [], skipped: 2, teams: { valley: { ...line, games: 0 }, opponent: { ...line, games: 0 } }, coming_soon: [] }) });
  const report = await insights.fetchInsights("token-b", 8, [19]);
  assert.equal(report.skipped, 2);
  assert.equal(report.teams.opponent.pts, null);
  assert.deepEqual(Array.from(report.teams.opponent.lines), []);
  assert.equal(timers.size, 0);
}

function nodes(tree) {
  if (!tree || typeof tree !== "object") return [];
  if (Array.isArray(tree)) return tree.flatMap(nodes);
  return [tree, ...nodes(tree.props.children)];
}
async function checkChatRecovery() {
  const slots = [];
  const cleanups = [];
  let cursor = 0;
  const element = (type, props) => ({ type, props: props || {} });
  const react = {
    useState(initial) {
      const index = cursor++;
      if (!(index in slots)) slots[index] = initial;
      return [slots[index], (value) => { slots[index] = typeof value === "function" ? value(slots[index]) : value; }];
    },
    useRef(initial) { return react.useState({ current: initial })[0]; },
    useEffect(effect) { const index = cursor++; if (!(index in slots)) { slots[index] = true; cleanups.push(effect()); } },
  };
  const subject = load("components/ChatPanel.tsx", {
    react,
    "react/jsx-runtime": { jsx: element, jsxs: element },
    "@/lib/chatApi": chat,
  }, "\nexport { ScopedChatPanel }; ");
  const render = () => { cursor = 0; return nodes(subject.ScopedChatPanel({ token: "token", teamId: 7, uploadId: 12 })); };
  const input = () => render().find((node) => node.type === "input");
  const submit = () => render().find((node) => node.type === "form").props.onSubmit({ preventDefault() {} });
  respond = never;
  input().props.onChange({ target: { value: "Score?" } });
  submit();
  const before = calls.length;
  submit();
  assert.equal(calls.length, before, "Busy chat cannot submit twice");
  expire();
  await flush();
  assert.equal(input().props.value, "Score?", "Timeout restores submitted question");
  assert.ok(render().some((node) => node.props.role === "alert"));
  submit();
  input().props.onChange({ target: { value: "New question" } });
  expire();
  await flush();
  assert.equal(input().props.value, "New question", "Timeout must not overwrite newer typing");
  submit();
  for (const cleanup of cleanups) cleanup?.();
  await flush();
  assert.equal(calls.at(-1)[1].signal.aborted, true, "Leaving chat cancels the request");
  assert.equal(timers.size, 0);
}

async function checkReadRecovery() {
  for (const [filename, name, api, props] of [
    ["SeasonView", "ScopedSeasonView", { "@/lib/seasonApi": season }, {}],
    ["ScoutingView", "ScopedScoutingView", { "@/lib/insightsApi": insights }, {}],
    ["ScoutingView", "OpponentReport", { "@/lib/insightsApi": insights }, { selection: "12,19" }],
  ]) {
    const slots = [];
    const effects = [];
    let cursor = 0;
    let retries = 0;
    let abandonedUpdates = 0;
    let unmounted = false;
    const react = {
      useState(initial) {
        const index = cursor++;
        if (!(index in slots)) slots[index] = initial;
        return [slots[index], (value) => {
          if (unmounted) abandonedUpdates++;
          slots[index] = typeof value === "function" ? value(slots[index]) : value;
        }];
      },
      useEffect(effect, deps) {
        const index = cursor++;
        if (!slots[index] || deps.some((value, position) => value !== slots[index].deps[position])) {
          slots[index]?.cleanup?.();
          slots[index] = { deps };
          effects.push(() => { slots[index].cleanup = effect(); });
        }
      },
    };
    const element = (type, properties) => ({ type, props: properties || {} });
    const subject = load(`components/${filename}.tsx`, {
      react,
      "react/jsx-runtime": { jsx: element, jsxs: element },
      "next/link": { default: "a" },
      "next/navigation": { useRouter: () => ({}) },
      "@/components/FilmShotChart": {},
      "@/components/InsightsPanel": {},
      "@/lib/dateTime": {},
      "@/lib/reviewApi": load("lib/reviewApi.ts"),
      ...api,
    }, `\nexport { ${name} };`);
    const render = () => {
      cursor = 0;
      const tree = nodes(subject[name]({ token: "token", teamId: 7, onRetry: () => retries++, ...props }));
      for (const effect of effects.splice(0)) effect();
      return tree;
    };
    respond = never;
    assert.ok(render().some((node) => node.props.role === "status"));
    expire();
    await flush();
    assert.ok(render().some((node) => node.props.role === "alert"), `${name} exposes timeout`);
    const before = calls.length;
    render().find((node) => node.type === "button").props.onClick();
    render();
    if (name === "OpponentReport") {
      assert.equal(calls.length, before + 1, "Report retries only after coach action");
      assert.ok(render().some((node) => node.props.role === "status"));
      unmounted = true;
      for (const slot of slots) slot?.cleanup?.();
      expire();
      await flush();
      assert.equal(abandonedUpdates, 0, "Departed report cannot receive stale errors");
    } else assert.equal(retries, 1, `${name} exposes the scoped remount retry`);
    assert.equal(timers.size, 0);
  }
}

(async () => {
  await checkApis();
  await checkChatRecovery();
  await checkReadRecovery();
  console.log("Coach request reliability passed: bounded headers/bodies, no replay, cancellation, honest partial data, chat draft recovery.");
})().catch((error) => { console.error(error); process.exitCode = 1; });
