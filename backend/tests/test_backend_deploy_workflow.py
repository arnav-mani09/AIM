import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import textwrap
import unittest


class BackendDeployWorkflowTest(unittest.TestCase):
    def setUp(self):
        self.workflow = Path(__file__).resolve().parents[2] / ".github/workflows/deploy-backend.yml"
        source = self.workflow.read_text()
        marker = "      - name: Wait for the new commit"
        step = source[source.index(marker):]
        self.command = textwrap.dedent(step.split("        run: |\n", 1)[1])
        self.health = {"status": "ok", "commit": "abcdef1"}
        self.ready = {"status": "ready", "scope": "film_database", "checks": {"film_database": "compatible"}}

    def run_probe(self, health=None, ready=None, health_code=0, ready_code=0):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            calls = root / "calls"
            fixture = root / "fixture.json"
            fixture.write_text(json.dumps({
                "health": self.health if health is None else health,
                "ready": self.ready if ready is None else ready,
                "health_code": health_code, "ready_code": ready_code,
            }))
            curl = root / "curl"
            curl.write_text(f"#!{sys.executable}\n" + textwrap.dedent("""\
                import json
                import os
                from pathlib import Path
                import sys
                endpoint = sys.argv[-1].rsplit('/', 1)[-1]
                if endpoint not in ('health', 'ready'):
                    raise SystemExit('Unexpected endpoint')
                with Path(os.environ['CALLS']).open('a') as output:
                    output.write(endpoint + '\\n')
                fixture = json.loads(Path(os.environ['FIXTURE']).read_text())
                if fixture[endpoint + '_code']:
                    raise SystemExit(fixture[endpoint + '_code'])
                value = fixture[endpoint]
                print(value if isinstance(value, str) else json.dumps(value))
                """))
            curl.chmod(0o755)
            for name, body in (("seq", "printf '1\\n2\\n'"), ("sleep", "exit 0")):
                executable = root / name
                executable.write_text("#!/bin/sh\n" + body + "\n")
                executable.chmod(0o755)
            environment = dict(os.environ, PATH=str(root) + os.pathsep + os.environ.get("PATH", ""),
                               FIXTURE=str(fixture), CALLS=str(calls), GITHUB_SHA="abcdef1234567890")
            result = subprocess.run(["bash", "-e", "-o", "pipefail", "-c", self.command],
                                    env=environment, text=True, capture_output=True, timeout=15)
            return result, calls.read_text().splitlines() if calls.exists() else []

    def test_matching_commit_and_film_database_readiness_succeed(self):
        result, calls = self.run_probe()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("health", calls)
        self.assertIn("ready", calls)

    def test_current_commit_without_ready_database_fails(self):
        result, unused = self.run_probe(ready={"status": "not_ready", "scope": "film_database"})
        self.assertNotEqual(result.returncode, 0)

    def test_readiness_http_error_fails(self):
        result, unused = self.run_probe(ready_code=22)
        self.assertNotEqual(result.returncode, 0)

    def test_wrong_readiness_scope_fails(self):
        result, unused = self.run_probe(ready={**self.ready, "scope": "liveness"})
        self.assertNotEqual(result.returncode, 0)

    def test_missing_compatibility_evidence_fails(self):
        result, unused = self.run_probe(ready={"status": "ready", "scope": "film_database"})
        self.assertNotEqual(result.returncode, 0)

    def test_malformed_readiness_response_fails_without_echoing_body(self):
        result, unused = self.run_probe(ready="private-upstream-response")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("private-upstream-response", result.stdout + result.stderr)

    def test_ready_database_does_not_accept_wrong_commit(self):
        result, unused = self.run_probe(health={"status": "ok", "commit": "old-sha"})
        self.assertNotEqual(result.returncode, 0)

    def test_matching_commit_with_failed_liveness_fails(self):
        result, unused = self.run_probe(health={**self.health, "status": "error"})
        self.assertNotEqual(result.returncode, 0)

    def test_health_http_failure_fails(self):
        result, unused = self.run_probe(health_code=22)
        self.assertNotEqual(result.returncode, 0)


class BackendDeployHookTest(unittest.TestCase):
    def run_hook(self, hook="https://deploy.example.test/private-hook", code=0, status="202"):
        workflow = Path(__file__).resolve().parents[2] / ".github/workflows/deploy-backend.yml"
        source = workflow.read_text().split("      - name: Trigger Render deploy", 1)[1]
        command = textwrap.dedent(source.split("        run: |\n", 1)[1].split("      - name:", 1)[0])
        with TemporaryDirectory() as directory:
            root = Path(directory)
            calls = root / "calls.jsonl"
            curl = root / "curl"
            curl.write_text(f"#!{sys.executable}\n" + textwrap.dedent("""\
                import json
                import os
                from pathlib import Path
                import sys
                with Path(os.environ['CALLS']).open('a') as output:
                    output.write(json.dumps(sys.argv[1:]) + '\\n')
                print(os.environ['HTTP_STATUS'], end='')
                print('private-provider-error', file=sys.stderr)
                raise SystemExit(int(os.environ['CURL_CODE']))
                """))
            curl.chmod(0o755)
            environment = {
                "PATH": str(root) + os.pathsep + os.environ.get("PATH", ""),
                "HOOK": hook, "GITHUB_SHA": "abcdef1234567890", "CALLS": str(calls),
                "CURL_CODE": str(code), "HTTP_STATUS": status,
            }
            result = subprocess.run(["bash", "-e", "-o", "pipefail", "-c", command],
                                    env=environment, capture_output=True, text=True, timeout=5)
            arguments = [json.loads(line) for line in calls.read_text().splitlines()] if calls.exists() else []
            return result, arguments

    def test_success_is_one_bounded_https_post_without_retries_or_redirects(self):
        result, calls = self.run_hook()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Deploy requested for abcdef1", result.stdout)
        self.assertEqual(len(calls), 1)
        arguments = calls[0]
        for option, expected in (("--connect-timeout", "5"), ("--max-time", "30"),
                                 ("--proto", "=https"), ("-X", "POST")):
            self.assertIn(option, arguments)
            self.assertEqual(arguments[arguments.index(option) + 1], expected)
        self.assertFalse({"--retry", "-L", "--location"}.intersection(arguments))
        self.assertNotIn("private-provider-error", result.stdout + result.stderr)
        self.assertNotIn("private-hook", result.stdout + result.stderr)

    def test_timeout_and_http_failures_never_replay_or_claim_success(self):
        for code, status in ((28, "000"), (22, "500"), (0, "302"), (0, "malformed")):
            with self.subTest(code=code, status=status):
                result, calls = self.run_hook(code=code, status=status)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(len(calls), 1)
                self.assertNotIn("Deploy requested", result.stdout + result.stderr)
                self.assertNotIn("private-provider-error", result.stdout + result.stderr)
                self.assertNotIn("private-hook", result.stdout + result.stderr)

    def test_missing_hook_does_not_invoke_curl(self):
        result, calls = self.run_hook(hook="")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
