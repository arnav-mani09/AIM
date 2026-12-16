"""Run detection on films already in R2, without the website (for research test games).

Usage:
    backend/.venv/bin/python worker/run_detection.py research/valley-vs-archbishop-mitty.mp4 [more keys...]

Starts detect_players on the deployed aim-film app with spawn(), so the GPU job keeps running
on Modal even if this laptop sleeps or drops its connection. It then waits for each result,
reconnecting after recognized transport failures. Repeated keys within one invocation
start one job. Rerunning the command starts new jobs; it does not resume previous calls
or check whether finished tracks already exist. Keep the printed call IDs for recovery.
"""

import json
import sys
import time

import modal
from grpclib import GRPCError, Status
from grpclib.exceptions import StreamTerminatedError
from modal.exception import ConnectionError as ModalConnectionError


def main(keys: list[str]) -> None:
    keys = list(dict.fromkeys(keys))
    if not keys:
        return
    detect = modal.Function.from_name("aim-film", "detect_players")
    calls = {}
    for key in keys:
        call = detect.spawn(key, environment="research")
        calls[key] = call
        print(f"started {key}: {call.object_id}", flush=True)
    for key, call in calls.items():
        while True:
            try:
                print(key, json.dumps(call.get()), flush=True)
                break
            except (ModalConnectionError, StreamTerminatedError, GRPCError) as exc:
                if isinstance(exc, GRPCError) and exc.status not in (
                    Status.DEADLINE_EXCEEDED, Status.UNAVAILABLE, Status.CANCELLED,
                    Status.INTERNAL, Status.UNKNOWN,
                ):
                    raise
                print(f"{key}: lost connection ({type(exc).__name__}), retrying", flush=True)
                time.sleep(30)


if __name__ == "__main__":
    main(sys.argv[1:])
