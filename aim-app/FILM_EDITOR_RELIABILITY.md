# Film editor reliability

## Failed processing recovery

Failed film processing now has a team-scoped retry action backed by
`POST /film/{uploadId}/processing/retry`. A synchronous pending ref prevents
same-turn duplicate requests. The response updates only film metadata, and the
normal status reader reconciles both success and ambiguous failure; the POST is
never automatically repeated. Processing responses resume polling, ready
responses expose optional shot review, and late responses after navigation are
ignored. Existing segment drafts, clips and statistics are not rewritten.

Unavailable or unsafe recovery remains a visible server error, including
unidentified workers that require support. The retry action is not a guarantee
that storage, workers, or statistical analysis are available. See
`backend/docs/processing-recovery.md` for admission and orphan-worker behavior.

The actual-source harness verifies the authenticated no-body transport, duplicate
click suppression, persisted-status reconciliation after success/lost response,
poll restart/termination, and ignored success/failure after unmount. These are
offline checks, not a live upload or worker run.

## Film status recovery

An initial metadata request failure previously left the film route in a permanent
error state: no polling was started and no retry control existed. Later polling
failures were silently ignored. The route now offers an authenticated, team-scoped
status retry, reports polling failures while retaining the last loaded workspace
and player, and clears the warning after recovery. Retry cleans up the old poller;
processing resumes polling and terminal ready/error responses stop it as before.
Initial failures do not automatically retry permission errors. No upload is
restarted and optional review, segment drafts, and unknown stats are unchanged.

`node scripts/check-film-workspace.cjs` exercises initial failure/retry, scoped
request arguments, processing recovery, failed polling with retained playback,
poller cleanup, and transition to ready with optional review available. These are
offline actual-source mocked-hook checks, not browser or live processing evidence.

## Playback failure isolation follow-up

The current route separates upload metadata/polling from segment loading. Ready
metadata stops processing polls immediately; slow or failed segment reads do not
block the player or optional shot review. Segment failures have an inline retry,
and publication failures stay inline rather than replacing the workspace. A late
segment-list response merges by ID with locally created segments so it cannot
discard a save that completed while loading. Unknown segment availability is not
presented as an empty successful list.

Run `node scripts/check-film-workspace.cjs` from `aim-app`, or use
`npm run test:reliability`. The committed actual-source mocked-hook harness has
71 assertions covering pending reads, failed reads/retry, publishing failure/retry,
processing-poll termination, concurrent creation, metadata failure, and unmount
cleanup, playback URL failure/retry, browser media errors, and importing status.
The original source fails its first assertion: pending segments hide the
player. These are offline component contracts, not browser or live API evidence.
TypeScript passes; targeted lint has no errors and four effect-state warnings
(three retained, one in the segment-loading effect).

Playback has distinct pending, unavailable, and failed states. A failed signed
playback request or browser media error exposes a deliberate retry, which obtains
a new URL without reloading film metadata. A pending import is not labeled a
playback failure. A failed proxy URL refresh does not discard an existing player.
Signed URLs remain component-local; no URLs or private film data enter the tests.

### Recovery preserves selected cuts

Independent offline review of `f7e0f70` reproduced two further failures. A video
error/retry remount reset a selected 30–40 second cut to the entire 3,600-second
film on the next metadata event. An overlapping list response and segment POST
response for ID 8 rendered two cards with the same React key.

Metadata now initializes the default range only once per keyed film instance;
manual edits and applying an existing segment also mark the range initialized.
Subsequent metadata updates duration without replacing the selection, and invalid
or nonpositive whole-second durations do not modify it. Successful segment saves
upsert by ID, complementing the existing list-side merge. The expanded harness
checks both response orders, canonical save fields, playback recovery, unchanged
selected endpoints, and the eventual submitted range. Before the fixes, the new
overlap regression fails with two cards instead of one. Both regressions pass
afterward. These remain mocked component checks, not live media/API verification.

The earlier record and embedded harness below describe the original scoped
change. Its expectation that processing polling retries segment reads is now
superseded by explicit segment retry; use the committed harness above for the
current failure-isolation contract.

### Early controls and in-flight drafts

Review of `e7402ee` reproduced an initialization regression: capturing the current
start before the first metadata event changed `[0, 0]` to `[-1, 0]` and marked it
initialized, so the first real duration could no longer repair it. Range controls
and time-capture buttons now wait for usable metadata; the handlers independently
ignore unavailable/nonfinite input, and clamp valid edits within the known film
duration. Invalid bounds or a non-ready film cannot reach segment creation even
through direct handler invocation. A valid existing segment can still be saved
without requiring successful browser playback. The first metadata event now
initializes normally after an ignored early interaction, while recovery continues
to preserve an already selected valid range.

An adjacent repro showed a successful in-flight create clearing the label/notes
typed for the next cut. A revision counter now covers range changes, label/notes
changes and applying an existing segment. Save results still upsert the committed
segment, but clear fields only if the submitted draft is unchanged. Successful
older saves explicitly acknowledge that the newer draft remains. Failure preserves
the draft, and the synchronous save lock remains effective until settlement.

The expanded actual-source harness reproduced `-1 !== 0` before the range fix and
`'' !== 'Next clip'` before the draft fix. Its 32 added assertions cover both early
time buttons, direct invalid saves, first metadata initialization, nonfinite time
capture, duplicate pending submission and late success/failure with newer drafts.
Default harness setup now explicitly delivers metadata before normal create tests;
those tests no longer fake successful zero-length segment creation. All 71 checks
pass without a browser, real media, network or live APIs.

## Scope and behavior

Only `app/dashboard/film/[uploadId]/page.tsx` and this document belong to this change. Other shared-checkout edits are intentionally untouched. Followed `AGENTS.md` and the installed Next.js `node_modules/next/dist/docs/01-app/03-api-reference/01-directives/use-client.md` guide.

- Loading a suggested segment sets both supplied endpoints directly in one React event, rather than clamping either endpoint against the previous form range. Existing individual slider constraints, labels, notes, and API payloads remain unchanged.
- A client editor instance is keyed by team and upload. Changing either remounts the editor, resetting upload, segments, clips, errors, token, form fields/status, duration, preview bounds, playback URL, video ref, and pending-write locks before the new editor is displayed.
- One effect owns initial upload/segment reads and the existing five-second processing poll. A cancellation flag guards every read continuation, error, and loading completion; cleanup clears the timer. A synchronous in-flight flag prevents overlapping poll reads. Error responses stop polling; ready responses stop after segment loading succeeds. The duplicate ready-status segment fetch is removed.
- The existing playback cancellation flag is retained and now also benefits from the scope-keyed editor cleanup. Old playback responses cannot replace a new editor's video.
- Create uses a synchronous ref lock, acquired before awaiting the API. Publication uses a per-segment ref set, so repeated clicks for the same segment cannot start overlapping writes while different segments can still publish independently. Publish buttons reflect the pending set. Locks release on success and failure.
- Write completions check editor lifetime before updating any state. A failed request never adds a segment/clip or claims success. Existing save messages and publication error handling are retained; publication failures still use the page-level error display.

The API helpers do not accept an AbortSignal. Cleanup therefore invalidates results rather than claiming to abort a request or undo a submitted server write. These are mounted-editor duplicate guards, not cross-session/server-side idempotency. No clip generation, processing backend, API contract, model, or inference behavior changes.

## Offline verification

No browser, network/API traffic, installs, dependencies, inference, live operations, commits, or delegation are used. The probe below executes the actual TSX after transpiling with the already installed TypeScript package. All imported APIs, navigation, JSX, hooks, local storage, and timers are mocked in an isolated Node VM. No Next server or React DOM renderer starts.

The small hook host preserves batched state updates between explicit renders, reconciles the keyed child, runs effect cleanup, records setters called after unmount, and can replay effects to exercise cleanup/setup behavior. Deferred promises expose responses in a controlled order. It is deliberately an ephemeral behavioral probe, not a replacement for React integration tests: it does not cover real DOM/video playback, scheduling guarantees, or server behavior.

### Reproduce

From `aim-app`, extract this document's JavaScript fence into a temporary directory:

```sh
mkdir -p /tmp/aim-film-reliability
node -e 'const fs = require("node:fs"); const doc = fs.readFileSync("FILM_EDITOR_RELIABILITY.md", "utf8"); fs.writeFileSync("/tmp/aim-film-reliability/probe.cjs", doc.match(/\x60\x60\x60javascript\n([\s\S]*?)\x60\x60\x60/)[1]);'

git show '53d3d0e:aim-app/app/dashboard/film/[uploadId]/page.tsx' > /tmp/aim-film-reliability/before.tsx
node /tmp/aim-film-reliability/probe.cjs /tmp/aim-film-reliability/before.tsx
# Expected nonzero exit: original regressions fail.
node /tmp/aim-film-reliability/probe.cjs 'app/dashboard/film/[uploadId]/page.tsx'
./node_modules/.bin/tsc --noEmit --incremental false
./node_modules/.bin/eslint 'app/dashboard/film/[uploadId]/page.tsx'
git diff --check
```

### Results recorded

- Original source: **2/13 groups pass, 11 fail**, including the demonstrated 0–10 to 20–30 selection becoming 9–30, duplicate create/publication writes, stale route/team state, late initial/nested reads, overlapping polls, late writes, duplicate ready loads, and effect cleanup replay. The original eight core regression groups all fail.
- Patched source: **13/13 groups pass**, including forward/backward range selection, same-render locks, independent concurrent publications, failure lock release, team-only/upload-only resets, late successful/failed reads and writes, serialized polling, silent transient poll failure, ready transition, initial failure, and effect cleanup replay. Initial-load failure and the narrow late-ready-poll control already passed before the fix.
- `./node_modules/.bin/tsc --noEmit --incremental false`: passes for the app.
- `./node_modules/.bin/eslint 'app/dashboard/film/[uploadId]/page.tsx'`: zero errors; three existing `react-hooks/set-state-in-effect` warnings (`setToken`, `setLoading`, `setVideoUrl`). Baseline ESLint reports the same three warnings.
- `git diff --check`: passes.

### Ephemeral harness

```javascript
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const ts = require(process.cwd() + '/node_modules/typescript');
const source = fs.readFileSync(process.argv[2], 'utf8');
const compiled = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, target: ts.ScriptTarget.ES2022 } }).outputText;
const deferred = () => { let resolve, reject; const promise = new Promise((yes, no) => { resolve = yes; reject = no; }); return { promise, resolve, reject }; };
const segment = (id = 1, start = 20, end = 30) => ({ id, start_second: start, end_second: end, label: 'Cut', notes: 'Note' });
const upload = (status = 'ready', title = 'Film') => ({ status, title, uploaded_at: '2026-01-01', has_proxy: false });

function setup() {
  let current, route = { team: '1', upload: '10' }, lateWrites = 0;
  const timers = new Map(), calls = [], pending = [];
  const api = Object.fromEntries(['fetchGameUpload', 'fetchFilmSegments', 'fetchFilmPlaybackUrl', 'createFilmSegment', 'publishFilmSegment'].map(name => [name, (...args) => {
    const task = deferred(); calls.push({ name, args, task }); pending.push(task); return task.promise;
  }]));
  const sameDeps = (left, right) => left && right && left.length === right.length && left.every((value, index) => Object.is(value, right[index]));
  class Host {
    constructor(fn) { this.fn = fn; this.slots = []; this.alive = true; }
    render(props = {}) {
      current = this; this.index = 0; this.effects = [];
      let tree = this.fn(props);
      current = null;
      if (typeof tree?.type === 'function') {
        if (!this.child || this.childKey !== tree.key) { this.child?.unmount(); this.child = new Host(tree.type); this.childKey = tree.key; }
        tree = this.child.render(tree.props);
      }
      this.tree = tree;
      for (const effect of this.effects) { effect.slot.cleanup?.(); effect.slot.cleanup = effect.fn(); }
      return tree;
    }
    unmount() { this.alive = false; this.child?.unmount(); for (const slot of this.slots) slot?.cleanup?.(); }
    replayEffects() { for (const slot of this.slots) if (slot?.fn) { slot.cleanup?.(); slot.cleanup = slot.fn(); } this.child?.replayEffects(); }
  }
  const react = {
    useState(initial) { const host = current, index = host.index++; const slot = host.slots[index] ??= { value: typeof initial === 'function' ? initial() : initial }; return [slot.value, value => { if (!host.alive) lateWrites++; slot.value = typeof value === 'function' ? value(slot.value) : value; }]; },
    useRef(value) { const host = current, index = host.index++; return host.slots[index] ??= { current: value }; },
    useMemo(fn, deps) { const host = current, index = host.index++; let slot = host.slots[index]; if (!slot || !sameDeps(slot.deps, deps)) slot = host.slots[index] = { deps, value: fn() }; return slot.value; },
    useEffect(fn, deps) { const host = current, index = host.index++; const slot = host.slots[index] ??= {}; if (!sameDeps(slot.deps, deps)) { slot.deps = deps; slot.fn = fn; host.effects.push({ slot, fn }); } },
  };
  const jsx = (type, props, key) => ({ type, props: props || {}, key });
  const router = { push() {} };
  const context = { exports: {}, Error, require(name) {
    if (name === 'react') return react;
    if (name === 'react/jsx-runtime') return { jsx, jsxs: jsx, Fragment: 'fragment' };
    if (name === 'next/navigation') return { useParams: () => ({ uploadId: route.upload }), useRouter: () => router, useSearchParams: () => ({ get: () => route.team }) };
    if (name === 'next/link') return { default: 'a' };
    if (name === '@/lib/teamApi') return api;
    if (name === '@/lib/dateTime') return { formatLocalDateTime: () => 'date' };
    if (name === '@/lib/filmIntake') return { filmStatusLabel: value => value };
    throw Error(name);
  }, window: { localStorage: { getItem: () => 'token' } }, setInterval(fn) { const id = {}; timers.set(id, fn); return id; }, clearInterval(id) { timers.delete(id); } };
  vm.runInNewContext(compiled, context);
  const root = new Host(context.exports.default);
  const render = () => root.render();
  const flush = async () => { for (let step = 0; step < 10; step++) { await Promise.resolve(); render(); } };
  const walk = (node, predicate) => { if (!node || typeof node !== 'object') return []; if (Array.isArray(node)) return node.flatMap(item => walk(item, predicate)); return [...(predicate(node) ? [node] : []), ...walk(node.props?.children, predicate)]; };
  const nodes = predicate => walk(root.tree, predicate);
  const text = node => typeof node === 'string' ? node : Array.isArray(node) ? node.map(text).join('') : node && typeof node === 'object' ? text(node.props?.children) : '';
  const button = label => nodes(node => node.type === 'button' && text(node) === label)[0];
  const requests = name => calls.filter(call => call.name === name);
  const resolveReads = async (status = 'ready', title = 'Film', segments = [segment()]) => { for (let round = 0; round < 4; round++) { for (const call of calls) { if (call.done || !call.name.startsWith('fetch')) continue; call.done = true; call.task.resolve(call.name === 'fetchGameUpload' ? upload(status, title) : call.name === 'fetchFilmSegments' ? segments : { url: 'offline-video' }); } await flush(); } };
  render();
  return { root, render, flush, nodes, button, requests, resolveReads, text, timers, get lateWrites() { return lateWrites; }, navigate(team, id) { route = { team, upload: id }; render(); }, async ready() { await flush(); await resolveReads(); } };
}

const tests = {
  async 'ready segments retry after transient failure without overlapping writes'() {
    for (const initial of [true, false]) {
      const app = setup(); await app.flush();
      if (!initial) {
        await app.resolveReads('processing');
        for (const tick of app.timers.values()) tick();
      }
      app.requests('fetchGameUpload').at(-1).task.resolve(upload()); await app.flush();
      app.requests('fetchFilmSegments').at(-1).task.reject(Error('segments temporary')); await app.flush();
      assert.equal(app.timers.size, 1, 'ready status must not strand a failed segment read');
      for (const tick of app.timers.values()) { tick(); tick(); }
      app.requests('fetchGameUpload').at(-1).task.resolve(upload()); await app.flush();
      app.requests('fetchFilmSegments').at(-1).task.resolve([segment()]); await app.flush();
      assert.equal(app.timers.size, 0); assert(app.button('Publish clip'));
      assert(!app.text(app.root.tree).includes('segments temporary'));
    }
  },
  async 'range loads both endpoints independently'() {
    const app = setup(); await app.ready();
    app.nodes(node => node.props?.id === 'segment-end')[0].props.onChange({ target: { value: '10' } }); app.render();
    app.button('Load into form').props.onClick(); app.render();
    assert.equal(app.nodes(node => node.props?.id === 'segment-start')[0].props.value, 20);
    assert.equal(app.nodes(node => node.props?.id === 'segment-end')[0].props.value, 30);
    app.nodes(node => node.props?.id === 'segment-start')[0].props.onChange({ target: { value: '29' } }); app.render();
    app.nodes(node => node.props?.id === 'segment-end')[0].props.onChange({ target: { value: '80' } }); app.render();
    app.button('Load into form').props.onClick(); app.render();
    assert.equal(app.nodes(node => node.props?.id === 'segment-start')[0].props.value, 20);
    assert.equal(app.nodes(node => node.props?.id === 'segment-end')[0].props.value, 30);
  },
  async 'create is locked within one render and retries failures'() {
    const app = setup(); await app.ready();
    const submit = app.nodes(node => node.type === 'form')[0].props.onSubmit;
    const first = submit({ preventDefault() {} }), duplicate = submit({ preventDefault() {} });
    assert.equal(app.requests('createFilmSegment').length, 1);
    app.requests('createFilmSegment')[0].task.reject(Error('save failed')); await Promise.all([first, duplicate]); await app.flush();
    assert(app.text(app.root.tree).includes('save failed')); assert(!app.text(app.root.tree).includes('Segment saved.'));
    const retry = app.nodes(node => node.type === 'form')[0].props.onSubmit({ preventDefault() {} });
    assert.equal(app.requests('createFilmSegment').length, 2); app.requests('createFilmSegment')[1].task.resolve(segment(2)); await retry;
  },
  async 'publication locks per segment and retries failures'() {
    const app = setup(); await app.ready(); const publish = app.button('Publish clip').props.onClick;
    const first = publish(), duplicate = publish(); assert.equal(app.requests('publishFilmSegment').length, 1);
    app.requests('publishFilmSegment')[0].task.reject(Error('publish failed')); await Promise.all([first, duplicate]);
    const retry = publish(); assert.equal(app.requests('publishFilmSegment').length, 2); app.requests('publishFilmSegment')[1].task.resolve({ id: 7, title: 'Published' }); await retry;
  },
  async 'different segments may publish concurrently'() {
    const app = setup(); await app.flush(); await app.resolveReads('ready', 'Film', [segment(), segment(2, 40, 50)]);
    const buttons = app.nodes(node => node.type === 'button' && app.text(node) === 'Publish clip');
    const first = buttons[0].props.onClick(), duplicate = buttons[0].props.onClick(), other = buttons[1].props.onClick();
    assert.equal(app.requests('publishFilmSegment').length, 2);
    for (const call of app.requests('publishFilmSegment')) call.task.resolve({ id: call.args[3], title: 'Published' });
    await Promise.all([first, duplicate, other]);
  },
  async 'route and team changes reset all visible editor state'() {
    for (const [team, id] of [['1', '11'], ['2', '10']]) {
      const app = setup(); await app.ready(); app.button('Load into form').props.onClick(); app.render();
      app.navigate(team, id);
      assert(!app.text(app.root.tree).includes('Film workspace')); assert.equal(app.nodes(node => node.type === 'video').length, 0);
      await app.flush(); await app.resolveReads('ready', 'New film');
      assert.equal(app.nodes(node => node.props?.id === 'segment-start')[0].props.value, 0);
      assert.equal(app.nodes(node => node.type === 'input' && node.props.type === 'text')[0].props.value, '');
    }
  },
  async 'late initial upload does not launch segment reads'() {
    for (const fail of [false, true]) {
      const app = setup(); await app.flush(); const old = app.requests('fetchGameUpload')[0];
      app.navigate('2', '11'); await app.flush(); if (fail) old.task.reject(Error('old read failed')); else old.task.resolve(upload()); await app.flush();
      assert.equal(app.requests('fetchFilmSegments').length, 0); assert.equal(app.lateWrites, 0);
      assert(app.text(app.root.tree).includes('Loading film'));
    }
  },
  async 'late segment and playback reads are ignored after cleanup'() {
    for (const fail of [false, true]) {
      const app = setup(); await app.flush(); app.requests('fetchGameUpload')[0].task.resolve(upload()); await app.flush();
      const oldReads = [...app.requests('fetchFilmSegments'), ...app.requests('fetchFilmPlaybackUrl')];
      app.root.unmount(); for (const read of oldReads) { if (fail) read.task.reject(Error('old read failed')); else read.task.resolve(read.name === 'fetchFilmSegments' ? [segment()] : { url: 'old' }); }
      for (let step = 0; step < 10; step++) await Promise.resolve();
      assert.equal(app.lateWrites, 0);
    }
  },
  async 'polls serialize and late polls cannot launch segment reads'() {
    const app = setup(); await app.flush(); await app.resolveReads('processing');
    for (const tick of app.timers.values()) { tick(); tick(); }
    assert.equal(app.requests('fetchGameUpload').length, 2);
    const poll = app.requests('fetchGameUpload')[1]; app.navigate('2', '11'); await app.flush();
    poll.task.resolve(upload()); await app.flush(); assert.equal(app.requests('fetchFilmSegments').length, 0); assert.equal(app.lateWrites, 0);
  },
  async 'late successful and failed writes cannot update another scope'() {
    for (const fail of [false, true]) {
      const app = setup(); await app.ready();
      const create = app.nodes(node => node.type === 'form')[0].props.onSubmit({ preventDefault() {} });
      const publish = app.button('Publish clip').props.onClick();
      app.navigate('2', '11'); await app.flush();
      for (const call of [...app.requests('createFilmSegment'), ...app.requests('publishFilmSegment')]) {
        if (fail) call.task.reject(Error('old error')); else call.task.resolve(call.name === 'createFilmSegment' ? segment(3) : { id: 8, title: 'old clip' });
      }
      await Promise.all([create, publish]); await app.flush(); assert.equal(app.lateWrites, 0);
      await app.resolveReads('ready', 'New film'); assert(!app.text(app.root.tree).includes('old error')); assert(!app.text(app.root.tree).includes('old clip'));
    }
  },
  async 'poll failures retry silently and ready loads segments once'() {
    const app = setup(); await app.flush(); await app.resolveReads('processing');
    assert.equal(app.requests('fetchFilmSegments').length, 0);
    for (const tick of app.timers.values()) tick();
    app.requests('fetchGameUpload')[1].task.reject(Error('temporary')); await app.flush();
    assert(!app.text(app.root.tree).includes('temporary')); assert.equal(app.timers.size, 1);
    for (const tick of app.timers.values()) tick();
    app.requests('fetchGameUpload')[2].task.resolve(upload()); await app.flush();
    assert.equal(app.requests('fetchFilmSegments').length, 1); assert.equal(app.timers.size, 1);
    app.requests('fetchFilmSegments')[0].task.resolve([segment()]); await app.flush(); assert(app.button('Publish clip')); assert.equal(app.timers.size, 0);
  },
  async 'late ready poll segments are ignored after navigation'() {
    const app = setup(); await app.flush(); await app.resolveReads('processing');
    for (const tick of app.timers.values()) tick();
    app.requests('fetchGameUpload')[1].task.resolve(upload()); await app.flush();
    const oldSegments = app.requests('fetchFilmSegments'); app.navigate('2', '11'); await app.flush();
    for (const call of oldSegments) call.task.resolve([segment()]); await app.flush(); assert.equal(app.lateWrites, 0);
    assert(app.text(app.root.tree).includes('Loading film'));
  },
  async 'initial failures stay errors without fabricated film'() {
    const app = setup(); await app.flush(); app.requests('fetchGameUpload')[0].task.reject(Error('load failed')); await app.flush();
    assert(app.text(app.root.tree).includes('load failed')); assert(!app.text(app.root.tree).includes('Film workspace'));
  },
  async 'effect cleanup replay ignores the earlier request'() {
    const app = setup(); await app.flush(); const old = app.requests('fetchGameUpload')[0]; app.root.replayEffects();
    assert.equal(app.requests('fetchGameUpload').length, 2); old.task.resolve(upload()); await app.flush();
    assert.equal(app.requests('fetchFilmSegments').length, 0); assert(app.text(app.root.tree).includes('Loading film'));
    app.requests('fetchGameUpload')[1].task.resolve(upload()); await app.flush();
    assert.equal(app.requests('fetchFilmSegments').length, 1);
  },
};
(async () => { let failures = 0; for (const [name, test] of Object.entries(tests)) { try { await test(); console.log('PASS', name); } catch (error) { failures++; console.log('FAIL', name, error.message); } } console.log(`${Object.keys(tests).length - failures}/${Object.keys(tests).length} passed`); process.exitCode = failures ? 1 : 0; })();
```

### Parent follow-up

The original thirteen groups independently pass. An added fourteenth group
demonstrated that the first patch stopped polling before a ready film's segment
request succeeded. A transient failure could therefore strand the segment list.
The timer now remains active until segments load, with the existing in-flight
guard preventing overlapping retries. Both initially ready films and films
transitioning to ready recover. All fourteen groups pass. The pending-segment
control above now expects a live timer until success. Local evidence:
`/tmp/aim-film-editor-parent-before-retry.log` (13/14 before the follow-up) and
`/tmp/aim-film-editor-parent-after.log` (14/14 afterward).

