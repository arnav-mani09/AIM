# Recover thumbnails before publishing film artifacts

## Demonstrated failures

A generated MP4 contains 0.2 seconds of video and four seconds of audio. The
existing container-duration-based thumbnail seek lands at 0.4 seconds, beyond
the video track. Actual ffmpeg fails thumbnail extraction, although proxy video
encoding succeeded. This previously failed the entire proxy job for a source
with readable video.

Separate synthetic subprocess controls show that successful encoder exit alone
does not establish that its requested file exists or contains bytes. Missing
thumbnail output could reach storage after the proxy upload; missing/empty
proxy output was also not checked before the first storage publication attempt.

## Fix

- Require a nonempty proxy file immediately after encoding.
- Keep the normal thumbnail seek and encoding settings when they work.
- If that seek fails or produces missing/empty output, retry once from the
  proxy's first video frame, without a seek.
- Require a nonempty thumbnail before either artifact is uploaded.

An encoding or fallback failure still raises and does not publish partial local
results. No source duration, audio, stream selection, geometry, model output or
artifact key changes. This does not truncate the audio or redefine the film
timeline; longer-audio container metadata remains unchanged.

## Validation

```sh
ml/.venv/bin/python -m unittest worker.test_proxy_publication \
  worker.test_proxy_dimensions worker.test_video_stream_binding \
  worker.test_film_orientation worker.test_film_probe -v
```

All 37 focused methods pass. The seven new publication methods produce five
assertion failures and three encoder/file-handling errors against the previous
source. They cover missing/empty files, failed seeks, fallback, preservation of
the no-retry success path and failure before publication.
The complete ML/worker suite passes 722 tests with network access denied.

The integration fixture executes the actual `_probe`, `_run` and `_make_proxy`
functions against the generated long-audio MP4, with fake local storage and
bounded test subprocesses. It verifies both artifacts exist, audio is retained,
the original duration is unchanged, and OpenCV decodes the recovered 640x320 red
thumbnail. No game footage, inference, training, cloud storage or paid calls run.

## Limits

The publication checks establish file presence and positive size, not universal
codec validity. The synthetic integration additionally decodes its JPEG. A
storage failure after the first upload can still leave an orphan artifact; this
is not an atomic or exactly-once multi-object publication guarantee. Remote
ffmpeg behavior, storage lifecycle cleanup and worker deployment remain separate
release checks. No basketball accuracy improvement is claimed.
