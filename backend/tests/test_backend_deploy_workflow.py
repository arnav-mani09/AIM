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


if __name__ == "__main__":
    unittest.main()
