"""Run scripts/sonar-new-code.py against a fake SonarQube and a fake docker.

Run: python3 -m unittest discover -s tests/scripts
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/sonar-new-code.py"

SONAR_WAY = {
	"profiles": [
		{"language": "py", "name": "Sonar way"},
		{"language": "web", "name": "Sonar way"},
	]
}


def fake_sonarqube(profiles_status, profiles_body):
	class Handler(BaseHTTPRequestHandler):
		def do_GET(self):
			url = urlparse(self.path)
			routes = {
				"/api/system/status": (200, {"status": "UP"}),
				"/api/authentication/validate": (200, {"valid": True}),
				"/api/qualityprofiles/search": (profiles_status, profiles_body),
			}
			status, body = routes.get(url.path, (500, {}))
			if url.path == "/api/qualityprofiles/search":
				assert parse_qs(url.query)["project"] == ["hub-core-check"]

			self.send_response(status)
			self.send_header("Content-Type", "application/json")
			self.end_headers()
			self.wfile.write(json.dumps(body).encode())

		def log_message(self, *args):
			pass

	server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
	threading.Thread(target=server.serve_forever, daemon=True).start()
	return server


class CheckProjectNotSetUp(unittest.TestCase):
	def setUp(self):
		self.tmp = Path(tempfile.mkdtemp(prefix="sonar-new-code-test."))
		self.addCleanup(shutil.rmtree, self.tmp)

		self.repo = self.tmp / "repo"
		self.repo.mkdir()
		git = ["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@t"]
		subprocess.run([*git, "init", "-q", "-b", "main"], check=True)
		subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "base"], check=True)
		subprocess.run([*git, "checkout", "-q", "-b", "work"], check=True)
		(self.repo / "erp-app").mkdir()
		(self.repo / "erp-app/new.py").write_text("x = 1\n")
		subprocess.run([*git, "add", "."], check=True)
		subprocess.run([*git, "commit", "-q", "-m", "change"], check=True)

		bin_dir = self.tmp / "bin"
		bin_dir.mkdir()
		self.docker_log = self.tmp / "docker-called"
		docker = bin_dir / "docker"
		docker.write_text(f"#!/bin/sh\ntouch {self.docker_log}\nexit 1\n")
		docker.chmod(0o755)
		self.path = f"{bin_dir}{os.pathsep}{os.environ['PATH']}"

	def run_check(self, profiles_status, profiles_body):
		server = fake_sonarqube(profiles_status, profiles_body)
		self.addCleanup(server.server_close)
		self.addCleanup(server.shutdown)

		env = {
			key: value
			for key, value in os.environ.items()
			if key not in ("GITHUB_ACTIONS", "SONAR_NEW_CODE_STARTED")
		}
		env |= {
			"PATH": self.path,
			"HOME": str(self.tmp / "home"),
			"SONAR_TOKEN": "test-token",
			"SONAR_HOST_URL": f"http://127.0.0.1:{server.server_address[1]}",
		}
		return subprocess.run(
			[sys.executable, str(SCRIPT), "--base", "main"],
			cwd=self.repo,
			env=env,
			capture_output=True,
			text=True,
			timeout=60,
		)

	def test_default_sonar_way_profiles_skip_without_scanning(self):
		result = self.run_check(200, SONAR_WAY)

		self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
		self.assertIn("SKIPPED", result.stderr)
		self.assertIn("one-time set-up", result.stderr)
		self.assertFalse(self.docker_log.exists(), "the scanner ran against Sonar way profiles")

	def test_missing_check_project_skips_without_scanning(self):
		result = self.run_check(404, {"errors": [{"msg": "Project 'hub-core-check' not found"}]})

		self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
		self.assertIn("SKIPPED", result.stderr)
		self.assertIn("does not exist", result.stderr)
		self.assertFalse(self.docker_log.exists(), "the scanner ran and would create the project")


if __name__ == "__main__":
	unittest.main()
