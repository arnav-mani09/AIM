const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");

const root = path.resolve(__dirname, "..");
const element = (type, props) => ({ type, props: props || {} });
const text = (node) => node == null || typeof node === "boolean" ? "" : Array.isArray(node)
  ? node.map(text).join("") : typeof node === "object" ? text(node.props.children) : String(node);
const nodes = (node, predicate) => !node || typeof node !== "object" ? [] : Array.isArray(node)
  ? node.flatMap((child) => nodes(child, predicate))
  : [...(predicate(node) ? [node] : []), ...nodes(node.props.children, predicate)];
function mount(relative) {
  const slots = [], effects = [], requests = [];
  let cursor = 0;
  const react = {
    useState(initial) {
      const index = cursor++;
      if (!(index in slots)) slots[index] = initial;
      return [slots[index], (value) => { slots[index] = typeof value === "function" ? value(slots[index]) : value; }];
    },
    useRef(initial) { return react.useState({ current: initial })[0]; },
    useEffect(effect, deps) {
      const index = cursor++, previous = slots[index];
      if (!previous || deps.some((value, offset) => !Object.is(value, previous.deps[offset]))) {
        previous?.cleanup?.();
        slots[index] = { deps };
        effects.push(() => { slots[index].cleanup = effect(); });
      }
    },
  };
  const subject = { exports: {} };
  vm.runInNewContext(ts.transpileModule(fs.readFileSync(path.join(root, relative), "utf8"), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX },
  }).outputText, {
    module: subject, exports: subject.exports, Error, Set,
    require(specifier) {
      if (specifier === "react") return react;
      if (specifier === "react/jsx-runtime") return { jsx: element, jsxs: element };
      if (specifier === "next/link") return { default: "a" };
      if (specifier === "@/components/GameSelector") return { default: "game-selector" };
      if (specifier === "@/lib/filmIntake") return { filmStatusLabel: (status) => status };
      if (specifier === "@/lib/dateTime") return { formatLocalDateTime: () => "date" };
      if (specifier === "@/lib/teamApi") return { fetchGameFilm: (...args) => new Promise((resolve, reject) => requests.push({ args, resolve, reject })) };
      throw new Error(`Unexpected import ${specifier}`);
    },
  });
  return {
    exports: subject.exports, requests,
    render(name, props) {
      cursor = 0;
      const tree = subject.exports[name](props);
      effects.splice(0).forEach((effect) => effect());
      return tree;
    },
  };
}
const settle = async () => { for (let turn = 0; turn < 10; turn++) await Promise.resolve(); };
const films = [
  { id: 11, game_id: 7, title: "First half", status: "ready" },
  { id: 12, game_id: 7, title: "Second half", status: "processing" },
  { id: 13, game_id: 8, title: "Other game", status: "ready" },
  { id: 14, game_id: null, title: "Unlinked", status: "ready" },
];
const props = { gameId: 7, teamId: 2, films, loading: false, error: null, onRefresh() {} };
(async () => {
  const harness = mount("components/GameFilmStats.tsx");
  const render = (changes = {}) => harness.render("GameFilmStats", { ...props, ...changes });
  let tree = render();
  assert.deepEqual(nodes(tree, (node) => node.type === "a").map((node) => node.props.href), [
    "/dashboard/film/11/review?team=2", "/dashboard/film/12/review?team=2",
  ]);
  assert.match(text(tree), /not combined/);
  assert.match(text(tree), /coach corrections/);
  assert.match(text(tree), /not analysis readiness/);
  assert.doesNotMatch(text(render({ films: [], loading: true })), /No film is linked/);
  assert.match(text(render({ films: [], loading: true })), /Loading linked films/);
  assert.doesNotMatch(text(render({ films: [], error: "Offline" })), /No film is linked/);
  assert.equal(nodes(render({ error: "Offline" }), (node) => node.type === "a").length, 2);
  assert.match(text(render({ films: [] })), /No film is linked/);
  const refresh = nodes(tree, (node) => node.type === "button")[0];
  assert.equal(refresh.props.disabled, false);
  assert.equal(nodes(render({ loading: true }), (node) => node.type === "button")[0].props.disabled, true);
  assert.match(text(render({ films: [{ ...films[0], status: "error", processing_error: "Proxy failed" }] })), /Proxy failed/);

  const loader = mount("components/GameFilmStats.tsx");
  let scope = { token: "synthetic-a", teamId: 2, gameId: 7 };
  const load = () => loader.render("LinkedGameFilmStats", scope);
  assert.equal(load().props.loading, true);
  assert.deepEqual(loader.requests[0].args, ["synthetic-a", 2]);
  loader.requests[0].resolve(films);
  await settle();
  assert.equal(load().props.films.length, 4);
  load().props.onRefresh();
  load();
  loader.requests[1].reject(new Error("Offline"));
  await settle();
  assert.equal(load().props.error, "Offline");
  assert.equal(load().props.films.length, 4);
  load().props.onRefresh();
  load();
  scope = { ...scope, teamId: 3 };
  assert.equal(load().props.films.length, 0);
  loader.requests[3].resolve([]);
  await settle();
  loader.requests[2].resolve(films);
  await settle();
  assert.equal(load().props.films.length, 0);
  assert.equal(load().props.error, null);
  scope = { ...scope, token: "synthetic-b" };
  assert.equal(load().props.films.length, 0);
  loader.requests[4].reject(new Error("New account failure"));
  await settle();
  assert.equal(load().props.error, "New account failure");
  load().props.onRefresh();
  load();
  loader.requests[5].resolve(films);
  await settle();
  assert.equal(load().props.error, null);
  assert.equal(load().props.films.length, 4);
  load().props.onRefresh();
  load();
  scope = { ...scope, teamId: 4 };
  assert.equal(load().props.error, null);
  assert.equal(load().props.loading, true);
  loader.requests[7].resolve([]);
  await settle();
  loader.requests[6].reject(new Error("Stale prior-team failure"));
  await settle();
  assert.equal(load().props.error, null);
  assert.equal(load().props.films.length, 0);

  const library = mount("components/FilmLibrary.tsx");
  const wrapped = library.render("default", { ...props, onDelete: async () => {} });
  tree = wrapped.type(wrapped.props);
  const links = nodes(tree, (node) => node.type === "a");
  assert.equal(links.filter((node) => text(node) === "Automatic stats & plays").length, 4);
  assert.equal(links.filter((node) => text(node) === "Manual game possessions").length, 3);
  assert.ok(links.some((node) => node.props.href === "/dashboard/film/12/review?team=2"));
  const dashboard = fs.readFileSync(path.join(root, "app/dashboard/page.tsx"), "utf8");
  const breakdown = fs.readFileSync(path.join(root, "app/dashboard/games/[gameId]/breakdown/page.tsx"), "utf8");
  assert.match(dashboard, /<GameFilmStats/);
  assert.match(dashboard, /filmListTeamId === filmTeamId && filmListToken === authToken \? filmList : \[\]/);
  assert.match(breakdown, /<LinkedGameFilmStats/);
  assert.ok(breakdown.indexOf("<LinkedGameFilmStats") < breakdown.indexOf("{loading ?"));
  assert.match(breakdown, /fetchShotChart\(token, Number\(teamId\), gameId\)/);
  console.log("Game/film navigation: actual TSX render/effect regressions and integration source guards passed");
})().catch((error) => { console.error(error); process.exitCode = 1; });
