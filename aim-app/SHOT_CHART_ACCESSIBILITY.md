# Keyboard-accessible film shot chart

Each located field-goal mark can now be focused with Tab and activated with
Enter or Space, using the same `onPick(event)` callback as a pointer click.
Space prevents default scrolling. Other keys, including Tab, are not intercepted.

Marks expose button semantics and a readable make/miss, point value, film time,
and optional jersey number. The SVG uses group rather than image semantics so
its interactive children are not intentionally collapsed into one image.
Focusing a mark displays its existing tooltip and a visible ring; losing pointer
hover does not erase keyboard focus. Team selectors announce their pressed state.

No shot coordinates, scoring/zone calculations, event exclusions, playback
contracts, or model rules change. Deleted shots, free throws, and field goals
without locations still do not appear as marks. Tooltips remain approximate
film-derived positions, not independently verified player locations.

## Verification

The local no-network transpiled-component probe is
`/tmp/aim-shot-chart-access.cjs`. It compares working source against `ec4082e`:

```sh
BASELINE=1 node /tmp/aim-shot-chart-access.cjs
node /tmp/aim-shot-chart-access.cjs
aim-app/node_modules/.bin/tsc --noEmit --incremental false --project aim-app/tsconfig.json
cd aim-app && ./node_modules/.bin/eslint components/FilmShotChart.tsx
```

Seven of eight checks fail against the baseline; all eight pass after changes.
They verify focusability/labels, Enter, Space, nonactivation keys, tooltip/ring
focus and blur (including pointer exit while focused), chart group semantics,
team selection, and preserved pointer activation/exclusions. The final control
passes before and after the change. Logs are saved locally at
`/tmp/aim-shot-chart-before.log` and `/tmp/aim-shot-chart-after.log`.

This mocks hooks/JSX and invokes handlers; it does not establish actual browser
tab order, screen-reader interoperability, rendered focus contrast, mobile
behavior, or playback integration. No browser was opened and no framework or
dependency was added. The harness/logs are local artifacts, not runtime code.
