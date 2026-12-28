# Online film and box-score shortlist — December 28, 2026

This is a sourcing shortlist, not a training-rights clearance or proof of complete
usable footage. No videos were downloaded, decoded, labeled, or used for inference.
YouTube page metadata and official college statistics pages were checked. The
videos were listed as playable, with game-length runtimes and matching broadcast
dates/teams; beginning-to-end coverage and camera suitability still need review.

## Proposed split — freeze before annotation or prediction review

| Role | Game and venue-local date | Official-channel broadcast | Official box score / play-by-play |
| --- | --- | --- | --- |
| Training | Calvin vs Hope — March 1, 2025; at Calvin | [Calvin Knights](https://www.youtube.com/watch?v=cimPQAze4JM) | [Calvin box score](https://calvinknights.com/sports/mens-basketball/stats/2024-25/hope-college/boxscore/8172) |
| Training | Calvin vs Trine — February 22, 2025; at Calvin | [Calvin Knights](https://www.youtube.com/watch?v=Qvcr-E1VZSU) | [Calvin box score](https://calvinknights.com/sports/mens-basketball/stats/2024-25/trine-university/boxscore/7660) |
| Training | Calvin vs Olivet — February 28, 2025; at Calvin | [Calvin Knights](https://www.youtube.com/watch?v=cVXwK_7owPg) | [Calvin box score](https://calvinknights.com/sports/mens-basketball/stats/2024-25/the-university-of-olivet/boxscore/8171) |
| Development validation; tuning allowed | Olivet vs Calvin — February 11, 2026; at Olivet | [University of Olivet Athletics](https://www.youtube.com/watch?v=7_hCu5JyRFk) | [Calvin box score](https://calvinknights.com/sports/mens-basketball/stats/2025-26/the-university-of-olivet/boxscore/8437) |
| Untouched end-to-end test; no tuning | Hope vs Calvin — January 22, 2025; at Hope | [Hope College Athletics](https://www.youtube.com/watch?v=fsDHlz2Pcjo) | [Hope box score](https://athletics.hope.edu/sports/mens-basketball/stats/2024-25/calvin-university/boxscore/17147) |
| Untouched end-to-end test; no tuning | Hope vs Albion — February 22, 2025; at Hope | [Hope College Athletics](https://www.youtube.com/watch?v=dogpff1cy3g) | [Hope box score](https://athletics.hope.edu/sports/mens-basketball/stats/2024-25/albion-college/boxscore/17156) |

Dates are the game dates at the venue, not necessarily the upload date or UTC
start date. Several broadcasts cross a UTC date boundary. Beware similarly named
2026 broadcasts and older rivalry games: the exact video IDs above were checked.

Training is intentionally grouped at Calvin; development is at Olivet; the final
tests are at Hope. This avoids sharing the same home camera/gym between the
proposed training and final-test groups. Teams and potentially players overlap;
this is not an unseen-team/player split. Venue labels come from the official
home/away schedule, not frame inspection. All are college broadcasts, so these
games cannot certify high-school tactical-film performance.

## Before downloading or uploading

1. Obtain an authorized original MP4/MOV or an explicitly permitted export from
   the broadcaster/rightsholder. Public viewing and a Premium subscription do
   not establish permission for commercial model training.
2. YouTube Premium's offline viewing is not an ordinary MP4 export. Do not try
   uploading its app/browser cache. See [YouTube's download help](https://support.google.com/youtube/answer/56100?hl=en)
   and [Premium offline help](https://support.google.com/youtube/answer/11977233?hl=en).
3. Save the corresponding box-score page as PDF, including both teams and the
   player statistics. Preserve play-by-play where available. Record source URL,
   retrieval date, game identity, rights/permission and hashes with the intake.
4. Confirm continuous live-play coverage and a usable court view. Replays,
   close-ups, edits and camera cuts need explicit exclusion/alignment handling;
   do not interpret unseen play as a detection failure or successful zero.
5. Keep every frame/clip of each game in its assigned role. Do not train on test
   crops, alternate encodes or another camera angle of a held-out game.
6. Final-test truth annotation must be independent of predictions. Freeze the
   labels and model before scoring. After using a test to tune, retire its
   untouched status and source a replacement; do not rename it back to test.

Box scores provide aggregate targets, not image boxes or complete frame-aligned
event truth. The development team still needs to annotate training frames and
adjudicate evaluation events. This should not require the coach to review whole
games for us. Hold assists/steals and player-credit claims to separate evidence
requirements; sourcing a player box score does not validate attribution.

## Suggested first delivery

Start with the first two training games and their box scores, after obtaining
usable authorized files. They are a manageable first intake; do not download all
six as Premium-only offline copies. Keep the final two games segregated from
training and tuning, even if all files arrive together.
