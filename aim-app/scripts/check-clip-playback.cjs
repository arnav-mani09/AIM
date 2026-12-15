const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");

const filename = path.resolve(__dirname, "../app/dashboard/clips/[clipId]/page.tsx");
const source = fs.readFileSync(process.argv[2] || filename, "utf8");
const output = ts.transpileModule(source, {
  fileName: filename,
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
}).outputText;
const element = (type, props, key) => ({ type, props: props || {}, key });
const text = (node) => node == null || typeof node === "boolean" ? "" : Array.isArray(node)
  ? node.map(text).join("") : typeof node === "object" ? text(node.props.children) : String(node);
function nodes(node, predicate) {
  if (!node || typeof node !== "object") return [];
  if (Array.isArray(node)) return node.flatMap((child) => nodes(child, predicate));
  return [...(predicate(node) ? [node] : []), ...nodes(node.props.children, predicate)];
}
const deferred = () => {
  let resolve;
  let reject;
  const promise = new Promise((success, failure) => { resolve = success; reject = failure; });
  return { promise, resolve, reject };
};
const instance = () => ({ slots: [], effects: [], cursor: 0, active: true });
const close = (current) => {
  if (!current) return;
  current.active = false;
  for (const slot of current.slots) slot?.cleanup?.();
};
const record = (id, title, overrides = {}) => ({
  id, title, uploaded_at: "2026-12-11T12:00:00Z", source_upload_id: id + 100,
  source_start_second: 10, source_end_second: 20, possession_context: [], ...overrides,
});

async function mount() {
  const root = instance();
  let child;
  let childKey;
  let owner;
  let route = { team: "1", clip: 11 };
  const reads = { metadata: [], playback: [] };
  const react = {
    useState(initial) {
      const current = owner;
      const index = current.cursor++;
      if (!(index in current.slots)) current.slots[index] = typeof initial === "function" ? initial() : initial;
      return [current.slots[index], (value) => {
        if (current.active) current.slots[index] = typeof value === "function" ? value(current.slots[index]) : value;
      }];
    },
    useRef(initial) { return react.useState(() => ({ current: initial }))[0]; },
    useEffect(effect, deps) {
      const current = owner;
      const index = current.cursor++;
      const previous = current.slots[index];
      if (!previous || deps.some((value, offset) => !Object.is(value, previous.deps[offset]))) {
        previous?.cleanup?.();
        current.slots[index] = { deps };
        current.effects.push(() => { current.slots[index].cleanup = effect(); });
      }
    },
  };
  const request = (kind) => (token, team, clip) => {
    const pending = { token, team, clip, ...deferred() };
    reads[kind].push(pending);
    return pending.promise;
  };
  const api = { fetchClip: request("metadata"), fetchClipPlaybackUrl: request("playback") };
  const router = { push() { throw new Error("Unexpected redirect"); } };
  const subject = { exports: {} };
  vm.runInNewContext(output, {
    module: subject, exports: subject.exports, Error,
    window: { localStorage: { getItem: () => "synthetic-token" } },
    requestAnimationFrame: (callback) => callback(),
    fetch() { throw new Error("Network forbidden"); },
    require(specifier) {
      if (specifier === "react") return react;
      if (specifier === "react/jsx-runtime") return { jsx: element, jsxs: element, Fragment: "fragment" };
      if (specifier === "next/link") return { default: "a" };
      if (specifier === "next/navigation") return {
        useRouter: () => router, useParams: () => ({ clipId: String(route.clip) }),
        useSearchParams: () => ({ get: () => route.team }),
      };
      if (specifier === "@/lib/teamApi") return api;
      if (specifier === "@/lib/dateTime") return { formatLocalDateTime: () => "Synthetic date" };
      throw new Error(`Unexpected import: ${specifier}`);
    },
  }, { filename });
  const renderFunction = (current, render) => {
    owner = current;
    current.cursor = 0;
    const tree = render();
    for (const effect of current.effects.splice(0)) effect();
    return tree;
  };
  const render = () => {
    const tree = renderFunction(root, subject.exports.default);
    if (typeof tree?.type !== "function") return tree;
    if (!child || childKey !== tree.key) {
      close(child);
      child = instance();
      childKey = tree.key;
    }
    return renderFunction(child, () => tree.type(tree.props));
  };
  const flush = async () => {
    for (let turn = 0; turn < 8; turn += 1) { render(); await Promise.resolve(); }
    return render();
  };
  await flush();
  return {
    reads, render, flush,
    async navigate(team, clip) { route = { team, clip }; await flush(); },
    async ready(clip = record(11, "First clip"), url = "synthetic-first-video") {
      reads.metadata.at(-1).resolve(clip);
      reads.playback.at(-1).resolve({ url });
      await flush();
    },
    video() { return nodes(render(), (node) => node.type === "video")[0]; },
    click(label) {
      const button = nodes(render(), (node) => node.type === "button" && text(node) === label)[0];
      assert.ok(button, `Missing ${label}`);
      button.props.onClick();
    },
    close() { close(root); close(child); },
  };
}

async function main() {
  let passed = 0;
  let failed = 0;
  async function check(name, run) {
    const harness = await mount();
    try { await run(harness); passed += 1; console.log(`PASS ${name}`); }
    catch (error) { failed += 1; console.error(`FAIL ${name}: ${error.message}`); }
    finally { harness.close(); }
  }
  await check("pending playback is loading, not a failure", async (harness) => {
    harness.reads.metadata[0].resolve(record(11, "First clip"));
    const tree = await harness.flush();
    assert.match(text(tree), /Loading video/);
    assert.doesNotMatch(text(tree), /preview failed/);
  });
  await check("late metadata cannot replace another team's clip", async (harness) => {
    const old = harness.reads.metadata[0];
    await harness.navigate("2", 22);
    await harness.ready(record(22, "Second clip"), "synthetic-second-video");
    old.resolve(record(11, "First clip"));
    assert.match(text(await harness.flush()), /Second clip/);
    assert.doesNotMatch(text(harness.render()), /First clip/);
  });
  await check("late metadata failure cannot hide the new clip", async (harness) => {
    const old = harness.reads.metadata[0];
    await harness.navigate("2", 22);
    await harness.ready(record(22, "Second clip"));
    old.reject(new Error("Old clip failure"));
    assert.match(text(await harness.flush()), /Second clip/);
    assert.doesNotMatch(text(harness.render()), /Old clip failure/);
  });
  await check("new metadata cannot play an old signed URL", async (harness) => {
    await harness.ready();
    await harness.navigate("1", 22);
    harness.reads.metadata.at(-1).resolve(record(22, "Second clip"));
    await harness.flush();
    assert.equal(harness.video(), undefined);
    assert.match(text(harness.render()), /Loading video/);
  });
  await check("team-only navigation resets clip and video immediately", async (harness) => {
    await harness.ready();
    await harness.navigate("2", 11);
    assert.doesNotMatch(text(harness.render()), /First clip/);
    assert.equal(harness.video(), undefined);
    await harness.ready(record(11, "Other team clip"), "synthetic-other-team-video");
    assert.equal(harness.video().props.src, "synthetic-other-team-video");
  });
  await check("late playback cannot replace the new signed URL", async (harness) => {
    const old = harness.reads.playback[0];
    await harness.navigate("2", 22);
    await harness.ready(record(22, "Second clip"), "synthetic-second-video");
    old.resolve({ url: "synthetic-old-video" });
    await harness.flush();
    assert.equal(harness.video().props.src, "synthetic-second-video");
  });
  await check("failed playback can retry without reloading metadata", async (harness) => {
    harness.reads.metadata[0].resolve(record(11, "First clip"));
    harness.reads.playback[0].reject(new Error("Synthetic signing failure"));
    await harness.flush();
    harness.click("Retry video");
    await harness.flush();
    assert.equal(harness.reads.metadata.length, 1);
    assert.equal(harness.reads.playback.length, 2);
    harness.reads.playback[1].resolve({ url: "synthetic-refreshed-video" });
    await harness.flush();
    assert.equal(harness.video().props.src, "synthetic-refreshed-video");
  });
  await check("media failure exposes recovery", async (harness) => {
    await harness.ready();
    assert.equal(typeof harness.video().props.onError, "function");
    harness.video().props.onError();
    await harness.flush();
    assert.equal(harness.video(), undefined);
    harness.click("Retry video");
    await harness.flush();
    assert.equal(harness.reads.playback.length, 2);
  });
  await check("clip boundary stops playback", async (harness) => {
    await harness.ready();
    const video = { currentTime: 25, pauseCalls: 0, pause() { this.pauseCalls += 1; } };
    const node = harness.video();
    node.props.ref.current = video;
    node.props.onTimeUpdate();
    assert.equal(video.currentTime, 20);
    assert.equal(video.pauseCalls, 1);
  });
  await check("native play replays a completed clip", async (harness) => {
    await harness.ready();
    const video = { currentTime: 20 };
    const node = harness.video();
    node.props.ref.current = video;
    assert.equal(typeof node.props.onPlay, "function");
    node.props.onPlay();
    assert.equal(video.currentTime, 10);
  });
  await check("standalone clip starts at zero", async (harness) => {
    await harness.ready(record(11, "Standalone", { source_upload_id: null, source_start_second: null, source_end_second: null }));
    const video = { currentTime: 9 };
    const node = harness.video();
    node.props.ref.current = video;
    node.props.onLoadedMetadata();
    assert.equal(video.currentTime, 0);
  });
  await check("resuming within clip keeps the current position", async (harness) => {
    await harness.ready();
    const video = { currentTime: 15 };
    const node = harness.video();
    node.props.ref.current = video;
    node.props.onPlay?.();
    assert.equal(video.currentTime, 15);
  });
  await check("metadata failure is retryable", async (harness) => {
    harness.reads.metadata[0].reject(new Error("Synthetic clip read failure"));
    await harness.flush();
    harness.click("Retry clip");
    await harness.flush();
    assert.equal(harness.reads.metadata.length, 2);
    harness.reads.metadata[1].resolve(record(11, "Recovered clip"));
    harness.reads.playback[0].resolve({ url: "synthetic-video" });
    assert.match(text(await harness.flush()), /Recovered clip/);
  });
  await check("same-name summary rows retain distinct player keys", async (harness) => {
    await harness.ready(record(11, "Player summary", { stats_summary: { total_possessions: 3, players: [
      { player_id: 7, team_id: 1, player: "Alex Smith", team: "Home", jersey_number: "12", touches: 2 },
      { player_id: 8, team_id: 2, player: "Alex Smith", team: "Opponent", jersey_number: "12", touches: 1 },
    ] } }));
    const rows = nodes(harness.render(), (node) => node.type === "li");
    assert.equal(rows.length, 2);
    assert.equal(new Set(rows.map((row) => row.key)).size, 2);
  });
  await check("summary shows team and exact jersey label", async (harness) => {
    await harness.ready(record(11, "Player summary", { stats_summary: { total_possessions: 2, players: [
      { player_id: 7, team_id: 1, player: "Alex Smith", team: "Home", jersey_number: "00", touches: 2 },
    ] } }));
    const tree = harness.render();
    assert.match(text(tree), /Alex Smith.*#00.*Home/);
    assert.match(text(tree), /2 touches/);
  });
  await check("legacy summary remains readable without new identity fields", async (harness) => {
    await harness.ready(record(11, "Legacy summary", { stats_summary: { total_possessions: 2, players: [
      { player: "Legacy Player", touches: 2 },
    ] } }));
    assert.match(text(harness.render()), /Legacy Player/);
    assert.match(text(harness.render()), /2 touches/);
    assert.doesNotMatch(text(harness.render()), /undefined|null/);
  });
  console.log(`${passed} passed; ${failed} failed`);
  process.exitCode = failed ? 1 : 0;
}

main().catch((error) => { console.error(error); process.exitCode = 1; });
