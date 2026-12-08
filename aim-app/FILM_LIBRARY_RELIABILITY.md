# Film library deletion reliability

## Scope and contract

Only `components/FilmLibrary.tsx` and this document change. Read
`AGENTS.md` and installed `node_modules/next/dist/docs/01-app/03-api-reference/01-directives/use-client.md`
before implementation. The client directive remains first; the existing dashboard
client supplies the unchanged callback props. No new dependencies or framework.

Read-only inspection of `app/dashboard/page.tsx` found that `handleDeleteUpload`:

- Returns `Promise<void>`; missing auth/team and cancelled confirmation resolve normally.
- Owns confirmation, awaits `deleteGameFilm`, and removes the row only after that await.
- Catches backend failures and writes `filmStatus`/`filmFeedback`, **without rejecting**.
- Passes the separately managed `filmError` to the library; it does not pass deletion feedback.

Consequently, fulfillment is not proof of deletion. The component neither removes
rows optimistically nor announces success. It renders the parent's `films` as the
source of truth. Confirmation, API calls, and backend DELETE semantics are unchanged.

Parent integration follow-up: the dashboard now forwards active-scope deletion
failures to this callback, so the row-level errors are used by the real parent,
not only mocked callbacks. Cancelled confirmation remains a resolved no-op.
Late settlements from abandoned scopes are ignored. See
`DASHBOARD_SCOPE_RELIABILITY.md` for that separate integration and its checks.

## Implementation

- A synchronous ref-backed per-film lock prevents duplicate actions from the same
  rendered handler, before React commits disabled state.
- Separate pending IDs allow different films to be removed concurrently. Each
  completion clears only its own ID; unrelated controls remain usable.
- Synchronous throws and rejected callbacks are consumed, displayed in a row-level
  alert associated with the remove button, and leave retry available. Retry clears
  only that film's prior error. Buttons expose their pending state with `aria-busy`.
- A team-keyed internal component resets local pending/error state, search, and
  filter on team changes, including deselection and returning to an earlier team.
  Old completions update only the unmounted instance, not the new team's state.
- Title/opponent search, ready/non-ready filtering, ready-only review links,
  progress labels, refresh, and parent-provided loading/error behavior remain intact.

## Exact offline checks

Run from `aim-app` using installed Node, TypeScript, React, and JSX runtime. The
script below transpiles the real component and invokes its handlers with deferred
mock callbacks. A tiny hook/element evaluator holds state until an explicit render
and discards keyed instances on unmount. It mocks Next Link, date formatting, and
status labels; it makes no requests and uses no browser or test framework.

The saved pre-change component was obtained with
`git show HEAD:aim-app/components/FilmLibrary.tsx`; that file matched the clean
component present at task start. Results:

| Assertion | Before | After |
| --- | --- | --- |
| Invoke one rendered handler twice before rerender; parent called once | FAIL: called twice | PASS |
| Start two different films; both pending; first completion leaves second pending | FAIL: unrelated button disabled; scalar state cannot represent both | PASS |
| Reject with `Error`; action resolves, inline associated alert appears, retry clears it | FAIL: handler rejects | PASS |
| Throw synchronously / reject a non-Error; inline message / fallback, retry enabled | FAIL: synchronous throw escapes | PASS |
| Reject two concurrent films in reverse order; retain both errors; retry clears only one | FAIL: neither inline error appears | PASS |
| Switch teams while pending, settle old failure during new deletion, deselect and return | FAIL: old callback rejection escapes | PASS |
| Settle error then switch teams; old error disappears | FAIL: initial inline error missing | PASS |
| Keep row and avoid success while pending or normally fulfilled without parent row removal; reflect later parent removal | PASS | PASS |
| Search opponent with trimmed mixed case, ready/non-ready filters and links, refresh callback/disabled state | PASS | PASS |

Totals: **before 2/9; after 9/9**. Baseline failures stop at each test's first
failed assertion; they are not evidence that every later assertion in that test
was exercised on the baseline. Rejections are awaited/caught by the harness to
observe the escaping-handler behavior without crashing the process.

Additional validation completed successfully:

```sh
./node_modules/.bin/tsc --noEmit --incremental false
./node_modules/.bin/eslint components/FilmLibrary.tsx
git diff --check
```

To reproduce, extract the single JavaScript block into a temporary `.cjs` file;
run it from `aim-app`. An optional argument selects a saved baseline TSX file:

```sh
CHECK="$(mktemp /tmp/film-library-check.XXXXXX).cjs"
sed -n '/^```js$/,/^```$/p' FILM_LIBRARY_RELIABILITY.md | sed '1d;$d' > "$CHECK"
node "$CHECK"
# Optional: node "$CHECK" /absolute/path/to/saved-before.tsx
```

## Limitations

- This is a deterministic mocked hook/element check, not React DOM integration.
  It does not exercise actual scheduling, Strict Mode, hydration, keyboard/focus
  behavior, screen-reader announcements, confirmation dialogs, or browser clicks.
- Successful results demonstrate only these UI assertions, not backend deletion,
  authorization, storage cleanup, live connectivity, or real API correctness.
- A parent that swallows deletion failures cannot supply a component-local failure
  through `Promise<void>`. Such failures remain in the parent's existing feedback;
  the library deliberately does not invent success or an error for fulfillment.
- Team scoping protects local state only. It cannot cancel an old parent operation,
  prevent stale parent list mutations, or determine the team provenance of an
  `error` prop with no team metadata. Parent loading/errors remain parent-owned.
- Deletion alerts follow their film rows and can be hidden by search/filtering or
  removed when the parent removes the row. Search/filter are reset on team switch.
- No browser, network, live APIs, commits, pushes, or deployments were used.

## Reproducible assertion script

```js
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const root = process.cwd();
const ts = require(`${root}/node_modules/typescript`);
const React = require(`${root}/node_modules/react`);
const jsx = require(`${root}/node_modules/react/jsx-runtime`);
const source = fs.readFileSync(process.argv[2] || `${root}/components/FilmLibrary.tsx`, 'utf8');
let active;
const hooks = {
  useState(initial) {
    const instance = active;
    const index = instance.cursor++;
    if (!(index in instance.slots)) instance.slots[index] = typeof initial === 'function' ? initial() : initial;
    return [instance.slots[index], value => {
      instance.slots[index] = typeof value === 'function' ? value(instance.slots[index]) : value;
    }];
  },
  useRef(initial) {
    const index = active.cursor++;
    return active.slots[index] ||= { current: initial };
  },
};
const compiled = ts.transpileModule(source, {
  compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
}).outputText;
const exportsObject = {};
vm.runInNewContext(compiled, {
  Error,
  exports: exportsObject,
  require(name) {
    if (name === 'react') return hooks;
    if (name === 'react/jsx-runtime') return jsx;
    if (name === 'next/link') return { __esModule: true, default: 'a' };
    if (name === '@/lib/dateTime') return { formatLocalDateTime: value => value };
    if (name === '@/lib/filmIntake') return { filmStatusLabel: status => ({ ready: 'Video ready', processing: 'Preparing video' })[status] || 'Updating' };
    throw Error(`Unexpected import: ${name}`);
  },
});
function mount(props) {
  const instances = new Map();
  return {
    props,
    render() {
      const retained = new Set();
      function expand(element, path) {
        if (Array.isArray(element)) return element.map((child, index) => expand(child, `${path}/${index}`));
        if (!React.isValidElement(element)) return element;
        if (typeof element.type === 'function') {
          const identity = `${path}/${element.type.name}/${element.key}`;
          retained.add(identity);
          let instance = instances.get(identity);
          if (!instance) instances.set(identity, instance = { slots: [], cursor: 0 });
          instance.cursor = 0;
          active = instance;
          return expand(element.type(element.props), identity);
        }
        return { type: element.type, props: element.props, children: expand(element.props.children, path) };
      }
      this.tree = expand(React.createElement(exportsObject.default, this.props), 'root');
      for (const identity of instances.keys()) if (!retained.has(identity)) instances.delete(identity);
      return this.tree;
    },
  };
}
function nodes(tree, predicate) {
  if (Array.isArray(tree)) return tree.flatMap(child => nodes(child, predicate));
  if (!tree || typeof tree !== 'object') return [];
  return [...(predicate(tree) ? [tree] : []), ...nodes(tree.children, predicate)];
}
function text(tree) {
  if (Array.isArray(tree)) return tree.map(text).join(' ');
  if (!tree || typeof tree === 'boolean') return '';
  return typeof tree === 'object' ? text(tree.children) : String(tree);
}
const film = (id, status = 'ready') => ({ id, title: `Game ${id}`, status, storage_url: '', uploaded_at: '2026-12-07', game_matchup: id === 1 ? 'Owls' : 'Bears' });
const defaults = { films: [film(1), film(2, 'processing')], teamId: 1, loading: false, error: null, onRefresh() {} };
const button = (app, id) => nodes(app.tree, node => node.type === 'button' && node.props['aria-label'] === `Remove Game ${id}`)[0];
function deferred() {
  let resolve, reject;
  const promise = new Promise((resolveValue, rejectValue) => { resolve = resolveValue; reject = rejectValue; });
  return { promise, resolve, reject };
}
let failures = 0;
async function test(name, run) {
  try { await run(); console.log(`PASS ${name}`); }
  catch (error) { failures++; console.log(`FAIL ${name}: ${error.message}`); }
}
(async () => {
  await test('same-render duplicate invokes parent once', async () => {
    const pending = deferred(); let calls = 0;
    const app = mount({ ...defaults, onDelete() { calls++; return pending.promise; } }); app.render();
    const handler = button(app, 1).props.onClick;
    const first = handler(); const second = handler();
    pending.resolve(); await Promise.all([first, second]);
    assert.equal(calls, 1);
  });
  await test('different films remain independently actionable and pending', async () => {
    const first = deferred(), second = deferred();
    const app = mount({ ...defaults, onDelete: id => id === 1 ? first.promise : second.promise }); app.render();
    const firstAction = button(app, 1).props.onClick(); app.render();
    const otherDisabled = button(app, 2).props.disabled;
    const secondAction = button(app, 2).props.onClick(); app.render();
    const bothPending = text(button(app, 1)).includes('Removing') && text(button(app, 2)).includes('Removing');
    first.resolve(); await firstAction; app.render();
    const secondStillPending = button(app, 2).props.disabled && text(button(app, 2)).includes('Removing');
    second.resolve(); await secondAction;
    assert.equal(otherDisabled, false); assert.ok(bothPending); assert.ok(secondStillPending);
  });
  await test('rejection is consumed, inline, and retryable', async () => {
    const app = mount({ ...defaults, onDelete: async () => { throw Error('Delete denied'); } }); app.render();
    await button(app, 1).props.onClick(); app.render();
    assert.match(text(app.tree), /Delete denied/);
    assert.ok(nodes(app.tree, node => node.props.role === 'alert').length);
    assert.ok(button(app, 1).props['aria-describedby']);
    app.props.onDelete = async () => {}; app.render(); await button(app, 1).props.onClick(); app.render();
    assert.doesNotMatch(text(app.tree), /Delete denied/); assert.equal(button(app, 1).props.disabled, false);
  });
  await test('synchronous throws and non-Error rejection use inline fallback', async () => {
    for (const onDelete of [() => { throw Error('Sync denied'); }, () => Promise.reject('denied')]) {
      const app = mount({ ...defaults, onDelete }); app.render();
      await button(app, 1).props.onClick(); app.render();
      assert.match(text(app.tree), /Sync denied|Could not remove/);
      assert.equal(button(app, 1).props.disabled, false);
    }
  });
  await test('concurrent errors stay per-film and retry clears only its error', async () => {
    const first = deferred(), second = deferred();
    const app = mount({ ...defaults, onDelete: id => id === 1 ? first.promise : second.promise }); app.render();
    const firstAction = button(app, 1).props.onClick(); const secondAction = button(app, 2).props.onClick();
    const firstResult = Promise.resolve(firstAction).catch(() => {});
    const secondResult = Promise.resolve(secondAction).catch(() => {});
    second.reject(Error('Second denied')); await secondResult;
    first.reject(Error('First denied')); await firstResult; app.render();
    assert.match(text(app.tree), /First denied/); assert.match(text(app.tree), /Second denied/);
    const retry = deferred(); app.props.onDelete = () => retry.promise; app.render();
    const retryAction = button(app, 1).props.onClick(); app.render();
    assert.doesNotMatch(text(app.tree), /First denied/); assert.match(text(app.tree), /Second denied/);
    retry.resolve(); await retryAction;
  });
  await test('team switch resets pending and ignores old completion, including return', async () => {
    const old = deferred(), current = deferred();
    const app = mount({ ...defaults, onDelete: () => old.promise }); app.render();
    const oldAction = button(app, 1).props.onClick(); app.render();
    app.props = { ...defaults, teamId: 2, onDelete: () => current.promise }; app.render();
    const reset = button(app, 1).props.disabled === false;
    const currentAction = button(app, 1).props.onClick(); app.render();
    old.reject(Error('Old team failure')); await oldAction; app.render();
    const isolated = button(app, 1).props.disabled && !text(app.tree).includes('Old team failure');
    current.resolve(); await currentAction;
    app.props.teamId = ''; app.render();
    assert.match(text(app.tree), /Choose a team/);
    app.props.teamId = 1; app.render();
    assert.ok(reset); assert.ok(isolated); assert.doesNotMatch(text(app.tree), /Old team failure/);
  });
  await test('settled errors do not survive team changes', async () => {
    const app = mount({ ...defaults, onDelete: async () => { throw Error('Team one denied'); } }); app.render();
    try { await button(app, 1).props.onClick(); } catch {}
    app.render(); assert.match(text(app.tree), /Team one denied/);
    app.props.teamId = 2; app.render();
    assert.doesNotMatch(text(app.tree), /Team one denied/);
  });
  await test('no optimistic removal or success on pending, cancelled, or swallowed failure', async () => {
    const pending = deferred();
    const app = mount({ ...defaults, onDelete: () => pending.promise }); app.render();
    const action = button(app, 1).props.onClick(); app.render();
    assert.equal(nodes(app.tree, node => node.type === 'li').length, 2);
    assert.doesNotMatch(text(app.tree), /success|removed/i);
    pending.resolve(); await action; app.render();
    assert.equal(nodes(app.tree, node => node.type === 'li').length, 2);
    assert.doesNotMatch(text(app.tree), /success|removed/i);
    app.props.films = [film(2, 'processing')]; app.render();
    assert.equal(nodes(app.tree, node => node.type === 'li').length, 1);
  });
  await test('search, status filters, ready links, and refresh behavior remain intact', async () => {
    let refreshes = 0;
    const app = mount({ ...defaults, onDelete: async () => {}, onRefresh() { refreshes++; } }); app.render();
    assert.match(text(app.tree), /Video ready/); assert.match(text(app.tree), /Preparing video/);
    assert.equal(nodes(app.tree, node => node.type === 'a' && text(node) === 'Stats & plays').length, 1);
    nodes(app.tree, node => node.type === 'input')[0].props.onChange({ target: { value: ' OWLS ' } }); app.render();
    assert.equal(nodes(app.tree, node => node.type === 'li').length, 1);
    nodes(app.tree, node => node.type === 'input')[0].props.onChange({ target: { value: '' } });
    nodes(app.tree, node => node.type === 'select')[0].props.onChange({ target: { value: 'pending' } }); app.render();
    assert.match(text(app.tree), /View status/); assert.doesNotMatch(text(app.tree), /Stats & plays/);
    nodes(app.tree, node => node.type === 'select')[0].props.onChange({ target: { value: 'ready' } }); app.render();
    assert.match(text(app.tree), /Open game/); assert.equal(nodes(app.tree, node => node.type === 'li').length, 1);
    const refresh = nodes(app.tree, node => node.type === 'button' && text(node) === 'Refresh library')[0]; refresh.props.onClick(); assert.equal(refreshes, 1);
    app.props.loading = true; app.render();
    assert.equal(nodes(app.tree, node => node.type === 'button' && text(node) === 'Refresh library')[0].props.disabled, true);
  });
  console.log(`RESULT ${9 - failures}/9 passed`);
  process.exitCode = failures ? 1 : 0;
})();
```
