# Dashboard scope reliability

## Scope

Only `app/dashboard/page.tsx` and this new document are part of this change. Shared-checkout edits to FilmLibrary, ChatPanel, ScoutingView, SeasonView, API helpers, models, and other files are not modified. No dependencies, installs, browser, network, live APIs, inference, commits, or delegation are used.

Read `AGENTS.md` and the installed `node_modules/next/dist/docs/01-app/02-guides/server-and-client-boundary.md` before implementation. The dashboard remains a client entry under its existing Suspense boundary; callback props remain within the client graph. No server boundary or serialization changes are introduced.

## Demonstrated defects and bounded fixes

- Film deletion swallowed rejected API promises into the upload form's status/feedback. Active-scope failures now reject to FilmLibrary's existing per-film error handling, retaining Error messages and supplying a stable fallback for non-Error rejections. Declining confirmation still resolves without an API call or state mutation. Rows are removed only after server success.
- Film/clip deletions could settle after a team or token change and filter another scope's rows, even when IDs overlap. A team/token scope identity, activated/retired in an effect, now guards success and failure settlement, including unmount and A → B → A transitions. Obsolete deletion failures are discarded instead of surfacing in the new scope. Same-scope clip failures retain their existing alert behavior.
- A pre-delete combined film/clip refresh could resolve after successful deletion and resurrect the removed row. Successful deletes now advance the existing request version before filtering, then trigger the existing refresh mechanism. Superseded refresh success/error/finally handlers cannot commit; no optimistic removal or permanent tombstones are introduced.
- The games request lacked cleanup guards on success, error, and finally. An old request could replace another team's list/error or clear its loading indicator. All three settlements now ignore retired requests; new-scope loading resets list/error/status.
- Existing clip data could display under a new team's label/link before effects ran, or after a failed replacement fetch. Games had the same render-time ownership gap. Scope-stamped loading/display gates hide old rows/errors immediately on team/token render changes; clips are cleared when replacement loading starts. Film rows additionally carry token ownership, including the existing upload/import/cancel-recovery insertion paths, rather than relying on team ID alone.
- Game creation also demonstrated a late cross-team append. The same scope guard protects its success, failure, form reset, and finally; a new scope resets submission status so an abandoned request cannot leave the form locked or unlock a newer submission.

## Preservation and limitations

The intake/recovery block (upload validation, link capability gating, duplicate-submit lock, upload/import, progress/session callbacks, pause/resume, cancellation reconciliation and feedback) is byte-identical to the baseline after removing the three added film-token ownership assignments. The probe checks this explicitly. Pending film sessions, polling interval, confirmation text, API signatures, and child components are unchanged. Clip rows already hide while refresh loading; clearing them at refresh start prevents stale rows surviving a failed refresh.

This is client-side settlement/display isolation, not request cancellation or a security boundary. Backend authorization remains necessary. Successful deletes guard already-started stale reads; a backend that returns obsolete rows from a *new* post-delete request is outside this guarantee (no speculative tombstone cache). The combined film/clip Promise.all, bootstrap/team-membership loading, broader auth lifecycle, child-local caches/errors, and upload/import/session settlement policy are not redesigned. In particular, existing pending upload recovery is preserved rather than silently cancelled on a team change. Same-scope create-versus-read ordering is unchanged.

The probes transpile the actual TSX, mock hooks, JSX, navigation, browser globals, and all request promises, and inspect actual handlers/state/rendered props. They deliberately do not mount child components or run the auth bootstrap; scope changes are supplied through the dashboard setters. They model effect cleanup and a render-before-effects window, not React concurrent scheduling, hydration, real DOM interaction, network transport, or backend consistency. There is no end-to-end/browser claim.

## Validation and reproduction

Run from `aim-app` using the already installed tools. The baseline blob is the exact dashboard content captured before this task, independent of concurrent commits elsewhere in the shared checkout. Baseline failure is intentional; the same assertions must pass on the patched page.

```sh
cd aim-app
git show a7f9109aa3cec04e504497d87963da60a50b2742 > /tmp/aim-dashboard-before.tsx
sed -n '/^```javascript$/,/^```$/p' DASHBOARD_SCOPE_RELIABILITY.md | sed '1d;$d' > /tmp/aim-dashboard-probes.cjs
BASELINE_DASHBOARD=/tmp/aim-dashboard-before.tsx node /tmp/aim-dashboard-probes.cjs /tmp/aim-dashboard-before.tsx
BASELINE_DASHBOARD=/tmp/aim-dashboard-before.tsx node /tmp/aim-dashboard-probes.cjs
./node_modules/.bin/tsc --noEmit --incremental false
./node_modules/.bin/eslint app/dashboard/page.tsx
git diff --check -- app/dashboard/page.tsx DASHBOARD_SCOPE_RELIABILITY.md
```

Observed: baseline **3/17 pass, 14/17 fail**; patched dashboard **17/17 pass**. Baseline passes are intake/recovery preservation, cancelled confirmation, and unchanged same-scope clip-error behavior. TypeScript and targeted ESLint exit 0; no TypeScript incremental cache is written. Diff whitespace check passes.

Exact assertions (including overlapping IDs, token/team variants, obsolete request errors/finally, clip-refresh resurrection, unmount, A → B → A, and a newer game creation still pending) are executable below. The baseline preservation assertion requires the environment variable shown above.

```javascript
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const root = process.cwd();
const ts = require(path.join(root, 'node_modules/typescript'));
const filename = process.argv[2] || path.join(root, 'app/dashboard/page.tsx');
const source = fs.readFileSync(filename, 'utf8').replace(
  '  return (\n    <main',
  '  globalThis.probe = { handleDeleteUpload, handleDeleteClip, handleCreateGame, setAuthToken, setFilmTeamId, setNewGameForm, filmList, clipList, gamesList, filmStatus, filmFeedback, filmLoading, clipLoading, gamesLoading, filmError, clipError, gamesError, newGameStatus };\n  return (\n    <main'
) + '\nexports.Dashboard = Dashboard;';
const compiled = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, target: ts.ScriptTarget.ES2022 } }).outputText;
const deferred = () => {
  let resolve, reject;
  const promise = new Promise((yes, no) => { resolve = yes; reject = no; });
  return { promise, resolve, reject };
};
const tick = async () => { for (let index = 0; index < 8; index++) await Promise.resolve(); };
function harness(tab = 'film') {
  const slots = [], pending = [], calls = { fetchGameFilm: [], fetchTeamClips: [], fetchGames: [], deleteGameFilm: [], deleteClip: [], createGame: [] };
  let cursor = 0, tree, confirm = true;
  const same = (left, right) => left && right && left.length === right.length && left.every((value, index) => Object.is(value, right[index]));
  const react = {
    useState(initial) {
      const index = cursor++;
      if (!slots[index]) slots[index] = { value: typeof initial === 'function' ? initial() : initial };
      return [slots[index].value, value => { slots[index].value = typeof value === 'function' ? value(slots[index].value) : value; }];
    },
    useRef(initial) { const index = cursor++; slots[index] ||= { current: initial }; return slots[index]; },
    useMemo(callback, deps) {
      const index = cursor++;
      if (!slots[index] || !same(slots[index].deps, deps)) slots[index] = { deps, value: callback() };
      return slots[index].value;
    },
    useEffect(callback, deps) {
      const index = cursor++;
      if (!slots[index] || !same(slots[index].deps, deps)) {
        const previous = slots[index];
        slots[index] = { deps, cleanup: previous?.cleanup };
        pending.push(() => {
          slots[index].cleanup?.();
          if (!callback.toString().includes('aim_access_token')) slots[index].cleanup = callback();
        });
      }
    },
  };
  const api = Object.fromEntries(Object.keys(calls).map(name => [name, (...args) => { const request = deferred(); calls[name].push({ ...request, args }); return request.promise; }]));
  const node = (type, props) => ({ type, props });
  const router = { push() {} };
  const context = {
    exports: {}, console, Error, AbortController, FormData, alert: message => alerts.push(message),
    window: { confirm: () => confirm, setInterval: () => 1, clearInterval() {}, addEventListener() {}, removeEventListener() {} },
    require(name) {
      if (name === 'react') return react;
      if (name === 'react/jsx-runtime') return { jsx: node, jsxs: node };
      if (name === 'next/navigation') return { useRouter: () => router, useSearchParams: () => ({ get: () => tab }) };
      if (name === '@/lib/teamApi') return { ...api, canManageRoster: () => true };
      if (name === '@/lib/useFilmCapabilities') return { useFilmCapabilities: () => ({ capabilities: null }) };
      if (name === '@/lib/dateTime') return { formatLocalDateTime: value => value };
      return { __esModule: true, default: name };
    },
  };
  const alerts = [];
  vm.runInNewContext(compiled, context);
  const render = (effects = true) => {
    cursor = 0;
    tree = context.exports.Dashboard();
    if (effects) { while (pending.length) pending.shift()(); }
    return context.probe;
  };
  render();
  context.probe.setAuthToken('token-A'); context.probe.setFilmTeamId(1); render(); render();
  const settle = async (film = [{ id: 7, title: 'A film', status: 'ready' }], clips = [{ id: 9, title: 'A clip' }], games = [{ id: 11, matchup: 'A game' }]) => {
    calls.fetchGameFilm.at(-1).resolve(film); calls.fetchTeamClips.at(-1).resolve(clips); calls.fetchGames.at(-1).resolve(games);
    await tick(); render();
  };
  const text = value => value == null || typeof value === 'boolean' ? '' : typeof value !== 'object' ? String(value) : Array.isArray(value) ? value.map(text).join(' ') : text(value.props?.children);
  const findLibrary = value => !value || typeof value !== 'object' ? null : Array.isArray(value) ? value.map(findLibrary).find(Boolean) : value.type === '@/components/FilmLibrary' ? value : findLibrary(value.props?.children);
  return { calls, render, settle, alerts, get state() { return context.probe; }, get library() { return findLibrary(tree)?.props; }, get text() { return text(tree); }, cancel() { confirm = false; }, unmount() { for (const slot of slots) slot?.cleanup?.(); } };
}
const tests = {
  async 'intake and recovery code is unchanged except film ownership tagging'() {
    if (!process.env.BASELINE_DASHBOARD) return;
    const before = fs.readFileSync(process.env.BASELINE_DASHBOARD, 'utf8');
    const intake = value => value.slice(value.indexOf('  const runFilmUpload ='), value.indexOf('  const handleTeamJoin =')).replace(/^\s*setFilmListToken\(authToken\);\n/gm, '');
    assert.equal(intake(fs.readFileSync(filename, 'utf8')), intake(before));
  },
  async 'delete failure rejects without upload feedback or removal'() {
    const test = harness(); await test.settle();
    const deletion = test.state.handleDeleteUpload(7);
    assert.equal(test.state.filmList.length, 1);
    test.calls.deleteGameFilm[0].reject(new Error('denied'));
    await assert.rejects(deletion, /denied/); test.render();
    assert.equal(test.state.filmList.length, 1); assert.equal(test.state.filmStatus, 'idle'); assert.equal(test.state.filmFeedback, '');
  },
  async 'confirmation cancellation is a resolved no-op'() {
    const test = harness(); await test.settle(); test.cancel();
    await test.state.handleDeleteUpload(7); test.render();
    assert.equal(test.calls.deleteGameFilm.length, 0); assert.equal(test.state.filmList.length, 1); assert.equal(test.state.filmFeedback, '');
  },
  async 'successful deletion is not optimistic and defeats old refresh'() {
    const test = harness();
    const deletion = test.state.handleDeleteUpload(7);
    test.calls.deleteGameFilm[0].resolve(); await deletion;
    test.calls.fetchGameFilm[0].resolve([{ id: 7, status: 'ready' }]); test.calls.fetchTeamClips[0].resolve([]);
    await tick(); test.render();
    assert.equal(test.state.filmList.length, 0);
    assert.ok(test.calls.fetchGameFilm.length >= 2, 'successful deletion revalidates');
    const loaded = harness(); await loaded.settle();
    const pending = loaded.state.handleDeleteUpload(7); loaded.render(); assert.equal(loaded.state.filmList.length, 1);
    loaded.calls.deleteGameFilm[0].resolve(); await pending; loaded.render(); assert.equal(loaded.state.filmList.length, 0);
  },
  async 'late upload and clip deletes cannot remove another scope rows'() {
    for (const changeToken of [false, true]) for (const kind of ['upload', 'clip']) {
      const test = harness(); await test.settle();
      const deletion = kind === 'upload' ? test.state.handleDeleteUpload(7) : test.state.handleDeleteClip(9);
      if (changeToken) test.state.setAuthToken('token-B'); else test.state.setFilmTeamId(2);
      test.render(); await test.settle();
      test.calls[kind === 'upload' ? 'deleteGameFilm' : 'deleteClip'][0].resolve(); await deletion; test.render();
      assert.equal(kind === 'upload' ? test.state.filmList.length : test.state.clipList.length, 1);
    }
  },
  async 'late clip failure does not alert another scope'() {
    const test = harness(); await test.settle(); const deletion = test.state.handleDeleteClip(9);
    test.state.setFilmTeamId(2); test.render(); test.calls.deleteClip[0].reject(new Error('old failure')); await deletion;
    assert.equal(test.alerts.length, 0);
  },
  async 'same scope clip failure retains row and existing alert behavior'() {
    const test = harness(); await test.settle(); const deletion = test.state.handleDeleteClip(9);
    test.calls.deleteClip[0].reject(new Error('clip denied')); await deletion; test.render();
    assert.equal(test.state.clipList.length, 1); assert.deepEqual(test.alerts, ['clip denied']);
  },
  async 'clip deletion defeats a pre-delete combined refresh'() {
    const test = harness(); const deletion = test.state.handleDeleteClip(9);
    test.calls.deleteClip[0].resolve(); await deletion;
    test.calls.fetchGameFilm[0].resolve([]); test.calls.fetchTeamClips[0].resolve([{ id: 9, title: 'deleted clip' }]);
    await tick(); test.render(); assert.equal(test.state.clipList.length, 0); assert.ok(test.calls.fetchTeamClips.length >= 2);
  },
  async 'late games success failure and finally cannot settle new scope'() {
    for (const reject of [false, true]) for (const changeToken of [false, true]) {
      const test = harness('games'); const old = test.calls.fetchGames[0];
      if (changeToken) test.state.setAuthToken('token-B'); else test.state.setFilmTeamId(2);
      test.render();
      if (reject) old.reject(new Error('A error')); else old.resolve([{ id: 11, matchup: 'A game' }]);
      await tick(); test.render(); assert.equal(test.state.gamesLoading, true); assert.equal(test.state.gamesError, null); assert.equal(test.state.gamesList.length, 0);
      await test.settle([], [], [{ id: 22, matchup: 'B game' }]); assert.equal(test.state.gamesList[0].id, 22);
    }
  },
  async 'old clips and games are hidden before switch effects and after failed load'() {
    for (const tab of ['film', 'games']) for (const changeToken of [false, true]) {
      const test = harness(tab); await test.settle(); assert.match(test.text, tab === 'film' ? /A clip/ : /A game/);
      if (changeToken) test.state.setAuthToken('token-B'); else test.state.setFilmTeamId(2);
      test.render(false); assert.doesNotMatch(test.text, /A clip|A game/);
      test.render(); test.calls.fetchGameFilm.at(-1).reject(new Error('B unavailable')); test.calls.fetchGames.at(-1).reject(new Error('B unavailable'));
      await tick(); test.render(); assert.doesNotMatch(test.text, /A clip|A game/);
    }
  },
  async 'old token film is hidden before effects'() {
    const test = harness(); await test.settle(); test.state.setAuthToken('token-B'); test.render(false);
    assert.equal(test.library.films.length, 0); assert.equal(test.library.error, null); assert.equal(test.library.loading, true);
  },
  async 'late game creation cannot populate another team'() {
    const test = harness('games'); await test.settle([], [], []);
    test.state.setNewGameForm({ matchup: 'A new game', scheduledAt: '2026-12-07T12:00', location: '' }); test.render();
    const creation = test.state.handleCreateGame({ preventDefault() {} });
    test.state.setFilmTeamId(2); test.render(); await test.settle([], [], []);
    test.calls.createGame[0].resolve({ id: 90, matchup: 'A new game' }); await creation; test.render(); assert.equal(test.state.gamesList.length, 0);
  },
  async 'scope round trip does not revive an old deletion owner'() {
    const test = harness(); await test.settle(); const deletion = test.state.handleDeleteUpload(7);
    test.state.setFilmTeamId(2); test.render(); test.state.setFilmTeamId(1); test.render(); await test.settle();
    test.calls.deleteGameFilm[0].resolve(); await deletion; test.render(); assert.equal(test.state.filmList.length, 1);
  },
  async 'unmount ignores pending deletions and read settlements'() {
    const test = harness(); await test.settle(); const deletion = test.state.handleDeleteUpload(7);
    test.state.setAuthToken('token-B'); test.render(); const clipDeletion = test.state.handleDeleteClip(9);
    test.unmount(); test.calls.deleteGameFilm[0].resolve(); test.calls.deleteClip[0].reject(new Error('unmounted'));
    test.calls.fetchGameFilm.at(-1).resolve([{ id: 70 }]); test.calls.fetchTeamClips.at(-1).resolve([{ id: 90 }]); test.calls.fetchGames.at(-1).resolve([{ id: 110 }]);
    await Promise.all([deletion, clipDeletion]); await tick(); test.render(false);
    assert.equal(test.state.filmList[0].id, 7); assert.equal(test.state.clipList.length, 0); assert.equal(test.state.gamesList.length, 0); assert.equal(test.alerts.length, 0);
  },
  async 'non-Error film rejection uses stable library fallback'() {
    const test = harness(); await test.settle(); const deletion = test.state.handleDeleteUpload(7);
    test.calls.deleteGameFilm[0].reject('unexpected'); await assert.rejects(deletion, /Failed to delete film/); test.render(); assert.equal(test.state.filmFeedback, '');
  },
  async 'late film failure is discarded rather than reaching a new scope'() {
    const test = harness(); await test.settle(); const deletion = test.state.handleDeleteUpload(7);
    test.state.setAuthToken('token-B'); test.render(); await test.settle();
    test.calls.deleteGameFilm[0].reject(new Error('old token failure')); await deletion; test.render();
    assert.equal(test.state.filmStatus, 'idle'); assert.equal(test.state.filmFeedback, ''); assert.equal(test.state.filmList.length, 1);
  },
  async 'late game creation failure and finally leave a new creation pending'() {
    const test = harness('games'); await test.settle([], [], []);
    test.state.setNewGameForm({ matchup: 'A new game', scheduledAt: '2026-12-07T12:00', location: '' }); test.render();
    const old = test.state.handleCreateGame({ preventDefault() {} });
    test.state.setFilmTeamId(2); test.render(); await test.settle([], [], []);
    const current = test.state.handleCreateGame({ preventDefault() {} });
    test.calls.createGame[0].reject(new Error('old game failure')); await old; test.render();
    assert.equal(test.state.gamesError, null); assert.equal(test.state.newGameStatus, 'loading');
    test.calls.createGame[1].resolve({ id: 91, matchup: 'B new game' }); await current; test.render(); assert.equal(test.state.newGameStatus, 'idle'); assert.equal(test.state.gamesList[0].id, 91);
  },
};
tests['same-render game submission sends once and unlocks after failure'] = async () => {
  const test = harness('games'); await test.settle([], [], []);
  test.state.setNewGameForm({ matchup: 'New game', scheduledAt: '2026-12-07T12:00', location: '' }); test.render();
  const handler = test.state.handleCreateGame;
  const first = handler({ preventDefault() {} });
  const second = handler({ preventDefault() {} });
  const count = test.calls.createGame.length;
  for (const request of test.calls.createGame) request.reject(new Error('Retry me'));
  await Promise.all([first, second]); test.render();
  assert.equal(count, 1);
  const retry = test.state.handleCreateGame({ preventDefault() {} });
  assert.equal(test.calls.createGame.length, 2);
  test.calls.createGame[1].resolve({ id: 88, matchup: 'New game' }); await retry; test.render();
  assert.equal(test.state.gamesList.length, 1);
  assert.equal(test.state.gamesError, null);
};
(async () => {
  let failures = 0;
  for (const [name, run] of Object.entries(tests)) {
    try { await run(); console.log(`PASS ${name}`); } catch (error) { failures++; console.log(`FAIL ${name}: ${error.message}`); }
  }
  console.log(`${Object.keys(tests).length - failures}/${Object.keys(tests).length} passed`);
  process.exitCode = failures ? 1 : 0;
})();
```

## Parent integration follow-up

The parent independently reran the original seventeen assertions, all passing.
An additional same-render submission probe reproduced two game-creation calls
from the same rendered handler. A scope-owned synchronous lock now sends one
call and releases on success/failure without letting an old scope unlock a new
submission. Starting a retry also clears the previous creation error. All
eighteen checks pass; the original seventeen-check fix without this lock passes
17/18. Local outputs: `/tmp/aim-dashboard-parent-before-lock.log` and
`/tmp/aim-dashboard-parent-after.log`. The script above includes the new check.
