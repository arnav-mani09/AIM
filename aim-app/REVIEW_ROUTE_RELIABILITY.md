# Review route scope reliability

## Failure and fix

The App Router can reuse the review page while the upload or search parameters
change. Previously, the existing data, shots, plays, selection, filters, playback,
errors and save locks remained attached to the reused component. A ready shot
from the previous film could therefore be displayed and corrected with the new
team/upload arguments before the replacement load finished. An old save lock
could also prevent the replacement load entirely. Load version ordering alone
does not clear already-ready state or isolate write settlements.

The route-reading outer page now renders a keyed `ReviewScope`. Its key contains
the raw upload parameter, raw team query parameter, and effective development-only
mock mode. All existing state, refs, effects, callbacks and child UI live inside
that boundary. Changing any scope key remounts the subtree, so the first render
has no previous data or actionable ready events. Unrelated query changes keep
the same scope, selection, filters and ongoing save. Changing mock query values
that do not change the effective mode does not introduce a new global mock rule.

The load effect also invalidates its version during cleanup, rejecting stale
load successes and errors after teardown. Existing playback cancellation,
polling cleanup and keyboard listener cleanup remain in place. Old write
callbacks retain the old team/upload arguments and old component setters/refs;
they cannot populate or unlock a new keyed instance. Already-issued writes are
not aborted or rolled back on the server. This is client lifecycle isolation,
not a change to API behavior or the shared global mock policy.

Only the review route and this document are changed by this task. The existing
keyboard safety effect is preserved byte-for-byte against the initial working
copy. No changes to models, stats, correction semantics, automatic insights or
optional coach review requirements are introduced.

## Local results

Run from the repository root using the already-installed Node, TypeScript and
ESLint. No browser, network, real APIs, inference, new dependencies or test
framework are used.

- Actual pre-change working source: **8/70 pass**, **62 fail**.
- Fixed working source: **70/70 pass**.
- Existing shortcut probe: **12/12 pass**; keyboard effect byte comparison passes.
- Full frontend TypeScript check passes.
- Review-route ESLint exits successfully with zero errors and one existing
  `react-hooks/set-state-in-effect` warning at `setToken("mock")`. The same
  warning is present when linting the pre-change source.

The harness checks upload, team and effective mock transitions; immediate empty
state; attempted corrections while the next load is pending; old load success
and rejection both before new effects and after the next response; and success
and rejection for all six write paths (shot/play correction, shot/play addition,
rerun, team swap). It also checks that an old settlement cannot release a new
save lock, correct same-scope targeting and locking, latest-load ordering,
failed-save preservation, pending poll/listener cleanup, reverse mock transition
and missing-team reset.

This is a deterministic mocked-hook/route check, not a real React renderer or
browser test. It transpiles the actual TSX, replacing only the stateful
component's top-level JSX return with exposed lexical state/callbacks. The actual
outer route/key, hook bodies, effects, load guards and write handlers execute.
The mock renderer models keyed unmount, hook storage, effect dependencies and
cleanup; it ignores setters belonging to unmounted instances. API imports are
strictly replaced with deferred promises. Child rendering, concurrent React,
Strict Mode replay, DOM behavior, hydration, real auth and backend cancellation
are outside its scope. The global mock implementation is deliberately not tested
or changed.

## Reproduce

Save the complete block below as `/tmp/aim-review-route.cjs`, then run the
commands following it. The harness reads the actual route from the current
checkout, or from `SOURCE` when supplied.

```js
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const root = process.cwd();
const ts = require(path.join(root, 'aim-app/node_modules/typescript'));
const filename = path.join(root, 'aim-app/app/dashboard/film/[uploadId]/review/page.tsx');
const source = fs.readFileSync(process.env.SOURCE || filename, 'utf8');
const ast = ts.createSourceFile(filename, source, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
const componentName = ast.statements.some(node => ts.isFunctionDeclaration(node) && node.name?.text === 'ReviewScope') ? 'ReviewScope' : 'ReviewPage';
const exposed = 'uploadId teamId mockOnly token data events plays selectedId saving savingRef loadVersionRef loadError actionError filter videoUrl swapping load update updatePlay addShot addPlay rerun swapTeams select setFilter'.split(' ');
const output = ts.transpileModule(source, {
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
  transformers: { before: [context => node => ts.visitNode(node, function visit(current) {
    if (ts.isFunctionDeclaration(current) && current.name?.text === componentName) {
      return ts.factory.updateFunctionDeclaration(current, current.modifiers, current.asteriskToken, current.name,
        current.typeParameters, current.parameters, current.type,
        ts.factory.updateBlock(current.body, current.body.statements.map(statement => ts.isReturnStatement(statement)
          ? ts.factory.createReturnStatement(ts.factory.createObjectLiteralExpression(exposed.map(name => ts.factory.createShorthandPropertyAssignment(name))))
          : statement)));
    }
    return ts.visitEachChild(current, visit, context);
  })] },
}).outputText;

function deferred(kind, args) {
  let resolve, reject;
  const promise = new Promise((yes, no) => { resolve = yes; reject = no; });
  return { kind, args, promise, resolve, reject };
}
const initialRoute = { uploadId: '11', team: '7', mock: null };
const transitions = {
  upload: { ...initialRoute, uploadId: '12' },
  team: { ...initialRoute, team: '8' },
  mock: { ...initialRoute, mock: '1' },
};
function fixture(marker) {
  return { marker, status: 'ready', events: [{ id: 1, t: 12, confidence: 0.5, status: 'draft', team: 'valley', shot_type: 'fg2', made: false, marker }],
    plays: [{ id: 1, t: 13, type: 'rebound', team: 'valley', status: 'draft', marker }] };
}
function mount(route = initialRoute) {
  let active, cursor, dirty = true, state, child, childKey;
  let currentRoute = route;
  const requests = [], timers = new Set(), listeners = new Set();
  const router = { push() {} };
  function instance() { return { slots: [], effects: [], mounted: true }; }
  const outer = instance();
  function unmount(owner) {
    owner.mounted = false;
    for (const slot of owner.slots) slot?.cleanup?.();
  }
  function useState(initial) {
    const owner = active, index = cursor++;
    if (!owner.slots[index]) owner.slots[index] = { value: typeof initial === 'function' ? initial() : initial };
    const slot = owner.slots[index];
    return [slot.value, value => {
      if (!owner.mounted) return;
      const next = typeof value === 'function' ? value(slot.value) : value;
      if (!Object.is(next, slot.value)) { slot.value = next; dirty = true; }
    }];
  }
  function useRef(initial) { return useState(() => ({ current: initial }))[0]; }
  function useMemo(factory, dependencies) {
    const index = cursor++, previous = active.slots[index];
    if (!previous || !dependencies.every((value, position) => Object.is(value, previous.dependencies[position]))) {
      active.slots[index] = { value: factory(), dependencies };
    }
    return active.slots[index].value;
  }
  function useEffect(effect, dependencies) {
    const owner = active, index = cursor++, previous = owner.slots[index];
    if (!previous || !dependencies.every((value, position) => Object.is(value, previous.dependencies[position]))) {
      const slot = { dependencies, cleanup: previous?.cleanup };
      owner.slots[index] = slot;
      owner.effects.push(() => { slot.cleanup?.(); slot.cleanup = effect(); });
    }
  }
  const react = { useState, useRef, useMemo, useEffect, useCallback: (callback, dependencies) => useMemo(() => callback, dependencies) };
  const api = {
    forceMock() {}, isUsingMock: () => currentRoute.mock === '1',
    playCoverage: () => ({ rebounds: 'available', turnovers: 'available' }),
    boxScore: () => ({ valley: {}, opponent: {} }),
  };
  for (const kind of ['fetchReviewEvents', 'fetchFilmPlaybackUrl', 'patchReviewEvent', 'patchReviewPlay', 'addReviewShot', 'addReviewPlay', 'rerunReviewEvents', 'swapReviewTeams']) {
    api[kind] = (...args) => { const request = deferred(kind, args); requests.push(request); return request.promise; };
  }
  const exports = {};
  vm.runInNewContext(output, {
    exports, process: { env: { NODE_ENV: 'development' } },
    window: { localStorage: { getItem: () => 'token' }, addEventListener: (_, listener) => listeners.add(listener), removeEventListener: (_, listener) => listeners.delete(listener) },
    setInterval: callback => { timers.add(callback); return callback; }, clearInterval: callback => timers.delete(callback),
    require(name) {
      if (name === 'react') return react;
      if (name === 'react/jsx-runtime') return { jsx: (type, props, key) => ({ type, props, key }), jsxs: (type, props, key) => ({ type, props, key }) };
      if (name === 'next/navigation') return { useParams: () => ({ uploadId: currentRoute.uploadId }), useRouter: () => router,
        useSearchParams: () => ({ get: name => currentRoute[name] ?? null }) };
      if (name === '@/lib/reviewApi' || name === '@/lib/teamApi') return api;
      if (name === 'next/link' || name.startsWith('@/components/')) return {};
      throw Error(`Unexpected import: ${name}`);
    },
  }, { filename, timeout: 10000 });
  function render() {
    dirty = false;
    active = outer; cursor = 0;
    const result = exports.default();
    if (typeof result.type === 'function') {
      if (!child || result.key !== childKey) {
        if (child) unmount(child);
        child = instance(); childKey = result.key;
      }
      active = child; cursor = 0;
      state = result.type(result.props);
    } else state = result;
    return state;
  }
  async function flush() {
    for (let iteration = 0; iteration < 20; iteration++) {
      if (dirty) render();
      for (const owner of [outer, child].filter(Boolean)) {
        for (const effect of owner.effects.splice(0)) effect();
      }
      await Promise.resolve();
    }
    assert.equal(dirty, false, 'hook renders settled');
    return state;
  }
  return { requests, flush, get state() { return state; },
    navigate(next) { currentRoute = next; return render(); },
    latest(kind) { return requests.filter(request => request.kind === kind).at(-1); },
    counts() { return { listeners: listeners.size, timers: timers.size }; },
  };
}
const tests = [];
function test(name, run) { tests.push({ name, run }); }
async function ready(app, marker = 'old') {
  await app.flush();
  app.latest('fetchReviewEvents').resolve(fixture(marker));
  app.latest('fetchFilmPlaybackUrl')?.resolve({ url: `film-${marker}` });
  await app.flush();
}
function fresh(state) {
  assert.equal(state.data, null, 'previous ready data is removed in the first render');
  assert.equal(state.events.length, 0); assert.equal(state.plays.length, 0);
  assert.equal(state.selectedId, null); assert.equal(state.saving, false);
  assert.equal(state.savingRef.current, false); assert.equal(state.swapping, false);
  assert.equal(state.videoUrl, null); assert.equal(state.loadError, null); assert.equal(state.actionError, null);
  assert.equal(state.filter, 'all'); assert.equal(state.token, null);
}
const actions = {
  patchReviewEvent: app => app.state.update(app.state.events[0], { made: true }),
  patchReviewPlay: app => app.state.updatePlay(app.state.plays[0], { status: 'fixed' }),
  addReviewShot: app => app.state.addShot(),
  addReviewPlay: app => app.state.addPlay('rebound', 'valley'),
  rerunReviewEvents: app => app.state.rerun(),
  swapReviewTeams: app => app.state.swapTeams(),
};
for (const [dimension, destination] of Object.entries(transitions)) {
  test(`${dimension}: stale visible shot cannot be written to new route while loading`, async () => {
    const app = mount(); await ready(app);
    const staleEvent = app.state.events[0];
    app.navigate(destination); await app.flush();
    const pending = app.state.update(staleEvent, { made: true });
    const write = app.latest('patchReviewEvent');
    if (write) write.resolve({ ...staleEvent, made: true });
    await pending; await app.flush();
    assert.equal(write, undefined, 'old ready event must not be sent using new route arguments');
  });
  for (const rejected of [false, true]) {
    test(`${dimension}: old load settles before new effects without leaking`, async () => {
      const app = mount(); await app.flush();
      const oldLoad = app.latest('fetchReviewEvents');
      app.navigate(destination);
      if (rejected) oldLoad.reject(Error('old load failed')); else oldLoad.resolve(fixture('stale'));
      await Promise.resolve(); await Promise.resolve();
      await app.flush();
      assert.equal(app.state.data, null, 'new load is still pending; old response must not populate it');
      assert.equal(app.state.loadError, null, 'old load error must not populate new scope');
    });
  }
  test(`${dimension}: immediate reset and no stale correction`, async () => {
    const app = mount(); await ready(app);
    app.state.select(app.state.events[0]); app.state.setFilter('unsure'); await app.flush();
    const staleEvent = app.state.events[0];
    fresh(app.navigate(destination));
    await app.flush();
    await app.state.update(staleEvent, { made: true });
    assert.equal(app.latest('patchReviewEvent'), undefined);
  });
  for (const rejected of [false, true]) {
    test(`${dimension}: stale load ${rejected ? 'rejection' : 'success'} cannot enter new scope`, async () => {
      const app = mount(); await app.flush();
      const oldLoad = app.latest('fetchReviewEvents'), oldVideo = app.latest('fetchFilmPlaybackUrl');
      app.navigate(destination); await app.flush();
      const nextLoad = app.latest('fetchReviewEvents');
      assert.notEqual(nextLoad, oldLoad, 'new scope starts its own load');
      nextLoad.resolve(fixture('new')); await app.flush();
      if (rejected) oldLoad.reject(Error('old load failed')); else oldLoad.resolve(fixture('stale'));
      oldVideo.resolve({ url: 'old-film' }); await app.flush();
      assert.equal(app.state.data.marker, 'new'); assert.equal(app.state.loadError, null);
      assert.notEqual(app.state.videoUrl, 'old-film');
    });
  }
  for (const [kind, invoke] of Object.entries(actions)) for (const rejected of [false, true]) {
    test(`${dimension}: old ${kind} ${rejected ? 'rejection' : 'success'} cannot affect new scope`, async () => {
      const app = mount(); await ready(app);
      const previousLoad = app.latest('fetchReviewEvents');
      const pending = invoke(app); await app.flush();
      const write = app.latest(kind);
      assert.equal(write.args[1], 7); assert.equal(write.args[2], 11, 'old write remains addressed to old route');
      app.navigate(destination); await app.flush();
      const nextLoad = app.latest('fetchReviewEvents');
      assert.notEqual(nextLoad, previousLoad, 'old save lock must not block new load');
      nextLoad.resolve(fixture('new')); await app.flush();
      const newPending = app.state.update(app.state.events[0], { made: true }); await app.flush();
      const newWrite = app.latest('patchReviewEvent');
      assert.equal(newWrite.args[1], Number(destination.team)); assert.equal(newWrite.args[2], Number(destination.uploadId));
      if (rejected) write.reject(Error('old save failed'));
      else write.resolve(kind === 'rerunReviewEvents' || kind === 'swapReviewTeams' ? fixture('stale') : { ...fixture('stale').events[0], made: true });
      await pending; await app.flush();
      assert.equal(app.state.data.marker, 'new'); assert.equal(app.state.events[0].marker, 'new');
      assert.equal(app.state.plays[0].marker, 'new'); assert.equal(app.state.selectedId, null);
      assert.equal(app.state.actionError, null); assert.equal(app.state.saving, true, 'old finally cannot unlock new save');
      newWrite.resolve({ ...fixture('new').events[0], made: true }); await newPending; await app.flush();
      assert.equal(app.state.saving, false); assert.equal(app.state.events[0].made, true);
    });
  }
}
for (const [kind, invoke] of Object.entries(actions)) for (const rejected of [false, true]) {
  test(`early old ${kind} ${rejected ? 'rejection' : 'success'} leaves new route empty`, async () => {
    const app = mount(); await ready(app);
    const pending = invoke(app); await app.flush();
    const write = app.latest(kind);
    app.navigate(transitions.upload);
    if (rejected) write.reject(Error('old save failed'));
    else write.resolve(kind === 'rerunReviewEvents' || kind === 'swapReviewTeams' ? fixture('stale') : { ...fixture('stale').events[0], made: true });
    await pending; await app.flush();
    assert.equal(app.state.data, null, 'old write settlement must not retain/populate ready data');
    assert.equal(app.state.events.length, 0); assert.equal(app.state.plays.length, 0);
    assert.equal(app.state.actionError, null); assert.equal(app.state.selectedId, null); assert.equal(app.state.saving, false);
  });
}
test('same scope: selection/filter, save targeting, lock and saved values survive rerender', async () => {
  const app = mount(); await ready(app);
  app.state.select(app.state.events[0]); app.state.setFilter('unsure'); await app.flush();
  const data = app.state.data, requestCount = app.requests.length;
  app.navigate({ ...initialRoute, unrelated: 'ignored' }); await app.flush();
  assert.equal(app.state.data, data); assert.equal(app.state.selectedId, 1); assert.equal(app.state.filter, 'unsure');
  assert.equal(app.requests.length, requestCount);
  const pending = app.state.update(app.state.events[0], { made: true });
  await app.state.update(app.state.events[0], { made: false }); await app.flush();
  assert.equal(app.requests.filter(request => request.kind === 'patchReviewEvent').length, 1);
  assert.equal(JSON.stringify(app.latest('patchReviewEvent').args.slice(0, 4)), JSON.stringify(['token', 7, 11, 1]));
  app.latest('patchReviewEvent').resolve({ ...fixture('saved').events[0], made: true });
  await pending; await app.flush();
  assert.equal(app.state.events[0].made, true); assert.equal(app.state.saving, false); assert.equal(app.state.actionError, null);
});
test('same scope: latest load wins and failed correction preserves saved values', async () => {
  const app = mount(); await ready(app);
  app.state.load(); const first = app.latest('fetchReviewEvents');
  app.state.load(); const second = app.latest('fetchReviewEvents');
  second.resolve(fixture('latest')); await app.flush(); first.resolve(fixture('older')); await app.flush();
  assert.equal(app.state.data.marker, 'latest');
  const pending = app.state.update(app.state.events[0], { made: true });
  app.latest('patchReviewEvent').reject(Error('write failed')); await pending; await app.flush();
  assert.equal(app.state.events[0].made, false); assert.match(app.state.actionError, /didn't save/); assert.equal(app.state.saving, false);
});
test('unmount invalidates old loads and removes pending poll/keyboard listeners', async () => {
  const app = mount(); await app.flush();
  const oldVersion = app.state.loadVersionRef;
  app.latest('fetchReviewEvents').resolve({ ...fixture('pending'), status: 'pending' }); await app.flush();
  assert.equal(app.counts().timers, 1);
  const before = oldVersion.current;
  app.navigate(transitions.upload); await app.flush();
  assert.ok(oldVersion.current > before, 'unmounted load version is invalidated');
  assert.equal(app.counts().timers, 0); assert.equal(app.counts().listeners, 1);
});
test('mock to authenticated and missing team transitions start empty', async () => {
  for (const destination of [initialRoute, { ...initialRoute, team: null }]) {
    const app = mount(transitions.mock); await ready(app);
    fresh(app.navigate(destination)); await app.flush();
    if (destination.team === null) assert.equal(app.state.token, null);
    else assert.equal(app.state.token, 'token');
  }
});
(async () => {
  let failed = 0;
  for (const { name, run } of tests) {
    try { await run(); console.log('PASS', name); }
    catch (error) { failed++; console.error('FAIL', name, error.message); }
  }
  console.log(`${tests.length - failed}/${tests.length} passed`);
  process.exitCode = failed ? 1 : 0;
})();

```

Run the fixed-source probe and static checks:

```sh
node /tmp/aim-review-route.cjs
./aim-app/node_modules/.bin/tsc --noEmit --incremental false --project aim-app/tsconfig.json
(cd aim-app && ./node_modules/.bin/eslint 'app/dashboard/film/[uploadId]/review/page.tsx')
```

For a reproducible route-reuse baseline after the fix, the following removes
only this task's boundary and load cleanup into a temporary source copy. It
leaves keyboard changes intact and never rewrites the checkout. The original
run used the initial working-copy snapshot at the same temporary path.

```sh
node <<'BASELINE'
const fs = require('node:fs');
const assert = require('node:assert/strict');
const filename = 'aim-app/app/dashboard/film/[uploadId]/review/page.tsx';
let source = fs.readFileSync(filename, 'utf8');
const begin = source.indexOf('  return (\n    <ReviewScope');
const end = source.indexOf('  const [token, setToken]', begin);
assert.ok(begin >= 0 && end > begin, 'expected keyed scope boundary');
source = source.slice(0, begin) + '  const router = useRouter();\n' + source.slice(end);
const cleanup = '  useEffect(() => {\n    load();\n    return () => {\n      loadVersionRef.current += 1;\n    };\n  }, [load]);';
assert.ok(source.includes(cleanup), 'expected load cleanup');
source = source.replace(cleanup, '  useEffect(load, [load]);');
fs.writeFileSync('/tmp/aim-review-route-before.tsx', source);
BASELINE
SOURCE=/tmp/aim-review-route-before.tsx node /tmp/aim-review-route.cjs
# Expected exit 1: 8/70 pass, demonstrating the route-reuse regression.
(cd aim-app && ./node_modules/.bin/eslint --stdin --stdin-filename 'app/dashboard/film/[uploadId]/review/page.tsx' < /tmp/aim-review-route-before.tsx)
```

The original local logs are `/tmp/aim-review-route-before.log` and
`/tmp/aim-review-route-after.log`. The separate existing keyboard probe is
`/tmp/aim-review-shortcuts.cjs`; its reproduction is documented in
`REVIEW_SHORTCUT_SAFETY.md`.

