#!/usr/bin/env python3
"""Read-only, unauthenticated deployed health and film-database contract probe."""

import argparse
import json
import multiprocessing
import re
import sys
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


MAX_BODY = 16384
REQUEST_TIMEOUT = 5
DEADLINE = 10


class SafeParser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid arguments. Use --help; do not supply credentials.\n")


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        return None


def origin(value):
    parsed = urlsplit(value)
    if (
        parsed.scheme != "https" or not parsed.hostname
        or parsed.username is not None or parsed.password is not None
        or parsed.path not in ("", "/") or parsed.query or parsed.fragment
        or any(character.isspace() or ord(character) < 32 for character in value)
        or "\\" in value
    ):
        raise ValueError("Invalid origin")
    parsed.port
    return value.rstrip("/")


def fetch(url):
    try:
        opener = build_opener(ProxyHandler({}), NoRedirects())
        request = Request(url, headers={"Accept": "application/json", "Cache-Control": "no-cache"}, method="GET")
        with opener.open(request, timeout=REQUEST_TIMEOUT) as response:
            if response.status != 200:
                return None
            body = response.read(MAX_BODY + 1)
        if len(body) > MAX_BODY:
            return None
        data = json.loads(body)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def request_worker(url, connection):
    try:
        connection.send(fetch(url))
    finally:
        connection.close()


def bounded_fetch(url):
    context = multiprocessing.get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    process = context.Process(target=request_worker, args=(url, sender))
    try:
        process.start()
        sender.close()
        if receiver.poll(DEADLINE):
            return receiver.recv()
        return None
    except (OSError, EOFError):
        return None
    finally:
        if process.pid is not None:
            if process.is_alive():
                process.terminate()
            process.join()
            process.close()
        receiver.close()
        sender.close()


def probe(base_url, expected_commit):
    health = bounded_fetch(base_url + "/health")
    ready = bounded_fetch(base_url + "/ready")
    health_ok = isinstance(health, dict) and health.get("status") == "ok" and health.get("commit") == expected_commit[:7]
    ready_ok = ready == {
        "status": "ready", "scope": "film_database",
        "checks": {"film_database": "compatible"},
    }
    return {
        "scope": "film_database", "health_commit": "verified" if health_ok else "failed",
        "ready_contract": "verified" if ready_ok else "failed",
        "passed": health_ok and ready_ok, "release_certified": False,
    }


def main(argv=None):
    parser = SafeParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--base-url", required=True, help="HTTPS origin only, without credentials, path or query.")
    parser.add_argument("--expected-commit", required=True, help="7-character or full 40-character Git SHA; server exposes seven characters.")
    parser.add_argument("--json", action="store_true")
    arguments = parser.parse_args(argv)
    try:
        base_url = origin(arguments.base_url)
        if not re.fullmatch(r"(?:[0-9a-f]{7}|[0-9a-f]{40})", arguments.expected_commit):
            raise ValueError("Invalid commit")
    except ValueError:
        parser.error("Invalid input")
    report = probe(base_url, arguments.expected_commit)
    if arguments.json:
        print(json.dumps(report, sort_keys=True))
    else:
        print("health_commit: " + report["health_commit"])
        print("ready_contract: " + report["ready_contract"])
        print("Release NOT CERTIFIED; worker, storage and end-to-end behavior are not checked.")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
