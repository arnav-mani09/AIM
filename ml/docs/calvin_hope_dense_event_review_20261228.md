# Opening made-basket timing review — December 28, 2026

These are **model-assisted draft intervals**, not independently adjudicated
ground truth. They locate visible basket sequences for subsequent labeling.
They are not detector predictions, accuracy measurements, or approved training
annotations. No model weights or event thresholds changed.

## Method and timebase

Inspected twelve rim-side stills per sequence at eight samples per recording
second. Labels on the sheets are approximate requested extraction times:
the ffmpeg FPS filter may shift sample phase. Intervals deliberately include
surrounding samples rather than claiming exact source-frame timestamps.
All times below are **recording seconds**, not game-clock seconds, and must
not be multiplied globally by two across seeks or broadcast cuts.

The source SHA-256 is
`be95738929682cb990539c644dbb536261e6fb92e6fdf6b7466b006133cbb73a`.
Evidence remains private beneath
`ml/data/intake/calvin-hope-recording-20261228/event-review/`.
Reference ordinals refer to the separate official scoring reference, not to
an independently verified frame-level shooter identity or point value.

## Candidate intervals

| Official ordinal | Candidate interval | Visible evidence | Evidence sheet |
| --- | --- | --- | --- |
| 2 | 24.25–24.875 | White-uniform layup approaches rim, ball reaches basket and is subsequently below it; earlier 24.75–26.125 sheet missed the approach. | `dense-02-earlier-sheet.jpg` |
| 3 | 41.125–41.5 | Ball above rim, at basket, then below net; orange-uniform drive context. | `dense-03-sheet.jpg` |
| 6 | 93.0–93.5 | Contested orange-uniform finish, ball above rim then through/below net. | `dense-06-sheet.jpg` |
| 9 | 152.375–152.875 | Descending ball above rim then clearly below net. | `dense-09-sheet.jpg` |
| 10 | 181.7–182.2 | White-uniform dunk with hand/rim occlusion and ball subsequently below basket. | `dense-10-sheet.jpg` |
| 13 | 241.2–241.7 | Baseline-camera layup: ball above rim, inside net, then below basket. | `dense-13-sheet.jpg` |
| 15 | 281.5–281.875 | Ball descends from above rim into net and then below basket. | `dense-15-sheet.jpg` |
| 16 | 291.65–292.15 | Baseline-camera ball descent; basket partly obscured by support, followed by ball below net. Wider interval retained. | `dense-16-sheet.jpg` |

No exact crossing instant, release instant, shooter ID, 2/3 classification,
missed-attempt inventory, or rebound credit is established by this table.
The first official basket remains absent from the previously inspected live
sequence. This does not establish whether it appears in a later replay.
Seven early free throws and fifty later scoring references still require
their own visibility review. This pass is intentionally biased toward known
makes and cannot serve as an event precision/recall denominator.

## Evidence hashes

SHA-256 of the reviewed sheets, in the same order as the table:

```text
6972d035243469379028596bdd8eeeb532d3f7192c03d7667ba7b5b2175a00e9  dense-02-earlier-sheet.jpg
8a2ee72225a3ddc460fd6b814847081b58067464d1fb2819587c584e30d2627f  dense-03-sheet.jpg
71acb5bc2849223dc8c2a328948a5ccdb7d64ea76945991b1239abdb6982999e  dense-06-sheet.jpg
eeb1da2228ab9b66e96fb98f4cc77692f3057ac13f9292527739d9e240aa069c  dense-09-sheet.jpg
df1bb717829d35ae95ec2f503fe4ed50007c273326ef7055f067d9be6453835f  dense-10-sheet.jpg
e43aaacd7908a7050f86cb725e145adcf5460d51905485bbcb5916bff34cd447  dense-13-sheet.jpg
0e7a64127ebdf50afd323116dc50bea12a1f44c23e7f6a8d65ad5db060f302cc  dense-15-sheet.jpg
cb878fef58b58513739f1c8b7b4ff0dbf473c5688455dc357d319d0353b9aefd  dense-16-sheet.jpg
```

## Next accuracy work

1. Independently adjudicate these intervals and inspect original frames before
   admitting event labels to an evaluation or training snapshot.
2. Correct every class on the 28 prepared detector frames, prioritizing the
   observed orange-uniform/padding ball false positives without dropping real
   balls or calling invisible balls misses.
3. Add misses, non-shot actions and replay exclusions to continuous reviewed
   windows before calculating detection precision/recall.
4. Compare the frozen baseline and any retrained candidate on the same
   separately reviewed development inputs. Keep this game out of final tests.

The independent review of the reference/task/prelabel tooling found no
actionable issue in its fourteen focused synthetic tests. That review did
not adjudicate these images or establish model accuracy.
