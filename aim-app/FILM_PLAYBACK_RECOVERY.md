# Film playback position recovery

The full-film workspace remembers finite, nonnegative playback positions during
time updates and before a media error removes the player. Explicit Retry video
fetches a fresh signed URL; replacement metadata restores the saved position,
clamped to the new duration. Retry does not automatically play, reload the film
record, or create segments. Position remains local to the mounted team/film
workspace; this is not cross-reload or cross-device resume.

The declarative time-update handler also keeps preview bounds attached to the
replacement player rather than a removed media element.
`node scripts/check-film-workspace.cjs` executes actual page source with mocked
hooks/media/requests. Cases cover 45-minute recovery, shorter replacement media,
and invalid error-time readings falling back to the last known position. These
checks do not verify browser seek behavior, signed URLs, or live full-game media.
