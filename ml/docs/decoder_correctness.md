# Decoder failure propagation

`worker/vision.py:read_frames` previously treated a short raw-video pipe read
as successful EOF and ignored the ffmpeg exit code. An invalid input or failed
decode could therefore return empty or truncated tracks as though inference
had completed. `detect_and_track` finishes before the worker publishes its
track document, so propagating these errors prevents publication on these
failure paths.

The reader now accumulates fragmented reads until a complete BGR frame is
available, rejects incomplete final frames, checks the decoder exit status,
and rejects zero-frame decodes. Closing the iterator early closes the pipe,
terminates a still-running child and reaps it. Valid sampled timestamps remain
`index / fps`; this does not introduce source PTS alignment.

## Verification

```sh
ml/.venv/bin/python -m unittest worker.test_vision -v
```

The first six mocked regression cases produced five failures against the
original reader. Eight cases now cover failed exit, truncated frames,
fragmented reads, empty output, valid frames, early close, already-exited
children and pipe read errors. A real local ffmpeg smoke test generated a
three-frame synthetic MP4, preserved all three timestamps and rejected both
a missing file and invalid video bytes. No game film or inference was used.

## Limits

This fixes failure reporting, not basketball accuracy. A decoder that exits
zero after concealing input damage can still omit content without this reader
detecting it. There is no new duration-completeness guarantee, source-frame
identity guarantee, decoder watchdog or inference cancellation contract.
Pushing worker source does not deploy it or repair previously cached tracks.
