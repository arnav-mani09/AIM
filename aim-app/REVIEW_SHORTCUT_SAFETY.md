# Review keyboard shortcut safety

The window-level review shortcuts previously handled Enter/Space even when a
focused button, link, selector, or SVG shot mark owned the key. A control could
therefore activate its intended action and also confirm/edit another shot or
toggle playback. `preventDefault()` in the shot chart alone did not protect
against this: the global listener did not check `defaultPrevented`.

The listener now ignores already-handled and composing events, and events from
native interactive/media controls, supported ARIA interactive controls, or
editable ancestors. Checking `closest()` covers nested button icons and SVG
marks as well as the control itself. Native controls keep their own key behavior.

Held keys no longer repeat score mutations, deletion, confirmation, shot
creation, or playback toggles. Holding J/K still navigates shots. Background
shortcuts, ordinary input typing, and browser-modifier shortcuts are preserved.
No API, stat rules, save locks, review requirement, or model behavior changes.

## Verification

The local `/tmp/aim-review-shortcuts.cjs` probe extracts the actual `onKey`
initializer with installed TypeScript, transpiles it, and invokes it with mocked
DOM targets and action callbacks. It does not copy the listener implementation.

```sh
BASELINE=1 node /tmp/aim-review-shortcuts.cjs
node /tmp/aim-review-shortcuts.cjs
aim-app/node_modules/.bin/tsc --noEmit --incremental false --project aim-app/tsconfig.json
cd aim-app && ./node_modules/.bin/eslint 'app/dashboard/film/[uploadId]/review/page.tsx'
```

Against frozen pre-fix source from `53d3d0e`, ten of twelve checks fail. All twelve
pass after changes. They cover buttons, nested icons, SVG buttons, selects,
links, video, editable descendants, prior default prevention, IME composition,
held mutation keys, preserved navigation, and ordinary typing/modifier controls.
Local logs: `/tmp/aim-review-shortcuts-before.log` and
`/tmp/aim-review-shortcuts-after.log`.

The mock `Element.closest()` checks intended handler selection, not actual
browser event propagation, DOM selector conformance, screen readers, or media
controls. No browser, server requests, dependencies, or new test framework was
used. Browser/assistive-technology verification remains unperformed.
