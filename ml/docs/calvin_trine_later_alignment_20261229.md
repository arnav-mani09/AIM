# Calvin–Trine: later recording alignment, 2026-12-29

Private development evidence only. Nine additional **scoreboard-state change brackets**, official scoring ordinals 13–21, extend the prior first twelve. These are not visual basket truth, shot-time labels, training labels, or a full-game accuracy result. Player attribution below comes from the existing official reference, not visual jersey identification.

## Source and method

- Read-only recording source is the path in `ml/data/intake/calvin-trine-recording-20261229/recording/intake.json`, SHA-256 `677ec28570a54b0167fc9ac9b97a5604e5f72ee1a8ad9f01f4a1abc0ed404f1b`.
- Existing `official-reference.json` and `opening-scoreboard-brackets-v1.json` were read, never overwritten. No network, cloud, installation, inference, training, audio decoding, or commits.
- Initial pass: 90 native 2088×1168 silent JPEG samples at recording seconds 970–1860, every ten seconds. Refinement: 36 native samples at two-second spacing, restricted to nine observed score-change windows. Six duplicate endpoint extractions retain absolute source PTS using `-copyts` and `showinfo`. Total 132 output frames; the initial pass remains below 100 frames.
- Native-resolution scoreboard crops use `(680,1030,1420,1130)` without resizing. Four sparse sheets and two dense sheets were visually inspected, plus full-frame context at 1100, 1256, 1700 and 1710 seconds and the preceding existing 960-second sample. The 1100-second frame shows a Trine huddle; 1700 is a dead-ball court view and 1710 a Calvin huddle. A stopped graphic is therefore not automatically a frozen video.
- New artifacts live exclusively in `ml/data/intake/calvin-trine-recording-20261229/later-alignment-02/`. `later-scoreboard-brackets-v1.json` binds every endpoint to its actual source PTS, frame filename and SHA-256. `dense-manifest.json` and `endpoint-manifest.json` preserve first-frame PTS logs. All endpoints below have source PTS exactly equal to the listed integer seconds.

## Additional brackets

Score order is **Calvin–Trine**. A bracket `(a,b]` means the score is still old at sampled source PTS `a` and is new at sampled source PTS `b`; it does not identify the exact first changed video frame or the basket moment. Endpoint images are `frame-SSSS.jpg`, except `endpoint-SSSS.jpg` at 1020, 1170, 1470, 1580, 1650 and 1700.

| Ordinal | Official reference | Official P1 clock | Official scorer | Delta | Score before → after | Source PTS bracket, seconds | Overlay clock before → after |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 13 | table-8-row-107 | 12:25 | Calvin Parker Swartz #02 | +2 | 18–2 → 20–2 | (1020,1022] | 12:27 → 12:25 |
| 14 | table-8-row-118 | 11:43 | Trine Emmanuel Megnanglo #42 | +2 | 20–2 → 20–4 | (1168,1170] | 11:45 → 11:43 |
| 15 | table-8-row-133 | 10:47 | Trine Emmanuel Megnanglo #42 | +2 | 20–4 → 20–6 | (1252,1256] | 10:53 → 10:49 |
| 16 | table-8-row-166 | 08:51 | Calvin Owen Varnado #03 | +1 | 20–6 → 21–6 | (1470,1472] | 08:51 → 08:51 |
| 17 | table-8-row-171 | 08:21 | Trine Aidan Smylie #05 | +3 | 21–6 → 21–9 | (1580,1582] | 08:20 → 08:18 |
| 18 | table-8-row-177 | 07:27 | Trine Cameron Awls #02 | +2 | 21–9 → 21–11 | (1648,1650] | 07:27 → 07:25 |
| 19 | table-8-row-178 | 07:06 | Calvin Ty Horky #32 | +2 | 21–11 → 23–11 | (1700,1702] | 07:07 → 07:07 |
| 20 | table-8-row-186 | 07:06 | Calvin Ty Horky #32 | +1 | 23–11 → 24–11 | (1826,1828] | 07:07 → 07:07 |
| 21 | table-8-row-187 | 06:54 | Trine Logan McKenzie #30 | +2 | 24–11 → 24–13 | (1846,1848] | 06:50 → 06:48 |

At 1170 the digit 4 is legible with score-animation particles nearby; 1180 provides stable corroboration. At 1254 the Trine score is obscured by animation, so that sample is deliberately not a bracket endpoint. The four-second bracket for ordinal 15 uses readable values on both sides.

## Clock mismatches and stalled overlays

Ordinal 15 already shows 20–6 at overlay 10:49, whereas official PBP says 10:47. Ordinal 17 associates the 6→9 change with official 08:21 even though sampled overlay values are 08:20 and 08:18. Ordinals 19 and 20 both have official 07:06 but overlay 07:07; their independently visible +2 and +1 updates occur more than two recording minutes apart and must stay separate. Ordinal 21 has official 06:54, with the graphic updating between overlay 06:50 and 06:48. These discrepancies remain explicit rather than being silently repaired. Reference association relies on cumulative scores, team, delta and ordered sequence, not clock equality.

Repeated sparse overlay clocks include 11:59 from 1050 through 1150 recording seconds, 08:38 from 1520 through 1560, and 07:07 from 1670 through 1820. These are sampled observations, not proof of continuous frozen frames. The changing huddle/court context demonstrates why game-clock subtraction cannot replace source-time inspection. No global constant-speed or continuous-coverage assertion is made.

## What remains unseen

The last inspected sparse frame, recording 1860 seconds, shows P1 06:36 and Calvin 24–Trine 13. The next official make is ordinal 22, `table-8-row-191`, Calvin Uchenna Egekeze #00 FT at 06:32 for 25–13; it is **not yet bracketed**. Ordinal 23 is the separate same-clock FT, `table-8-row-196`, for 26–13. Continue sparse sampling beyond 1860 rather than projecting either from game clock. With the prior twelve and these nine, 21 of 68 official scoring records have scoreboard brackets; 47 remain unbracketed. This is an inventory count, not detection accuracy or visual make coverage.

## Verification artifacts

`verification.json` records a fresh full-recording SHA-256 matching intake, unchanged source size/mtime/ctime/inode, verified hashes for all initial/dense frames and bracket endpoints, and aggregate decode wall time below the five-minute budget. `SHA256SUMS` inventories the finalized new private artifacts. Existing artifacts and the recording are not modified. JPEG evidence is derived and lossy; no basket visibility or precise action timestamp is certified.
