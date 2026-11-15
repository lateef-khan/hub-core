#!/usr/bin/env python3
"""Fail when this branch adds a SonarQube problem on a line it changed.

The no-mistakes lint step runs this (see .no-mistakes.yaml and scripts/pipeline-lint.sh). It scans the
branch's changed files with the local SonarQube, keeps the problems on the lines the branch added or
changed, and prints each one as `file:line rule message`. Exit 1 means the branch added a problem.

SonarQube Community Build cannot compare a branch with main, so "changed" comes from git: the lines in
the added or changed hunks of `git diff --unified=0 <merge-base of the base and HEAD>`, plus every line
of a new untracked file. Uncommitted edits count, so a fix round sees its own fix.

It scans into its own project, `hub-core-check`, so the main `hub-core` dashboard keeps the full scan.
That project must exist and use the "Hub Core" Python and HTML quality profiles, the same as `hub-core`.
When it does not exist, or uses other profiles (the default "Sonar way"), the check skips before the scan,
so the scanner never creates the project and the rules Hub Core turned off never block a branch.
One-time set-up, with the admin user token:
    curl -u "$TOKEN:" -X POST localhost:9000/api/projects/create -d project=hub-core-check -d name=...
    curl -u "$TOKEN:" -X POST localhost:9000/api/qualityprofiles/add_project \
        -d project=hub-core-check -d language=py -d 'qualityProfile=Hub Core'   # and language=web

The check only works on the laptop that runs SonarQube. It skips with a warning, and exits 0, when it
cannot do its job: no SonarQube answer, no token, no Docker, no set-up check project, a failed scan, or a
GitHub Actions runner.
A skip never blocks the work.

The token comes from SONAR_TOKEN. When it is not set, or the server rejects it, and ~/.local/bin/kp-run
exists, the script runs itself again under kp-run with the vault entry "Secret/SonarQube token". The
token is never printed.

Run it by hand from the repository root:
    scripts/sonar-new-code.py [--base origin/main]
"""

import argparse
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from base64 import b64encode
from pathlib import Path

HOST = os.environ.get("SONAR_HOST_URL", "http://localhost:9000")
PROJECT = "hub-core-check"
HUB_CORE_PROFILES = {"py": "Hub Core", "web": "Hub Core"}
SETUP_NOTE = "do the one-time set-up at the top of scripts/sonar-new-code.py"
KP_RUN = Path.home() / ".local/bin/kp-run"
KP_ENTRY = "Secret/SonarQube token:Password"
SCANNER_IMAGE = "sonarsource/sonar-scanner-cli"
CACHE_DIR = Path.home() / ".cache/sonar-new-code"
SCANNER_CACHE = CACHE_DIR / "scanner"
WORK_DIR = CACHE_DIR / "work"
LOCK_FILE = CACHE_DIR / "lock"

# The same scope as the hub-core dashboard scan (sonar-project.properties of that scan).
SOURCE_DIRS = ("erp-app", "rust")
EXCLUSIONS = ",".join(
	[
		"**/node_modules/**",
		"**/target/**",
		"**/dist/**",
		"**/build/**",
		"**/__pycache__/**",
		"**/.venv/**",
		"**/public/js/lib/**",
		"**/*.min.js",
		"**/package-lock.json",
		"**/Cargo.lock",
		"**/tests/fixtures/**",
		"**/__tests__/**",
		"**/*.test.*",
		"**/*.spec.*",
		"**/test_*.py",
		"rust/crates/*/tests/**",
		"**/www/*.js",
	]
)
TEST_INCLUSIONS = "**/__tests__/**,**/*.test.*,**/*.spec.*,**/test_*.py,rust/crates/*/tests/**"
TEST_EXCLUSIONS = "**/node_modules/**,**/target/**,**/tests/fixtures/**"

SCAN_TIMEOUT = 20 * 60
TASK_TIMEOUT = 15 * 60
LOCK_TIMEOUT = 30 * 60

HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


class Skip(Exception):
	"""The check cannot run here; warn and pass."""


def warn_skip(reason):
	print(
		f"sonar-new-code: SKIPPED, {reason}. The branch was not checked against SonarQube.", file=sys.stderr
	)


def git(*args):
	return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def resolve_base(base):
	for ref in (base, "main") if base == "origin/main" else (base,):
		try:
			return git("merge-base", ref, "HEAD").strip()
		except subprocess.CalledProcessError:
			continue

	raise Skip(f"cannot find the merge base of {base} and HEAD")


def in_scope(path):
	return path.split("/", 1)[0] in SOURCE_DIRS


def changed_lines(merge_base):
	"""Map each changed file in scope to the set of its added or changed line numbers."""
	# Fixed prefixes, so a user's diff.noprefix or diff.mnemonicPrefix setting cannot change the paths.
	options = ["--unified=0", "--no-color", "--no-ext-diff", "--src-prefix=a/", "--dst-prefix=b/"]
	diff = git("diff", *options, "--diff-filter=AMR", merge_base, "--")
	lines = {}
	path = None

	for row in diff.splitlines():
		if row.startswith("+++ "):
			name = row[4:]
			path = name[2:] if name.startswith("b/") else None
			continue

		match = HUNK.match(row)
		if match and path and in_scope(path):
			start, count = int(match.group(1)), int(match.group(2) or 1)
			lines.setdefault(path, set()).update(range(start, start + count))

	untracked = git("ls-files", "--others", "--exclude-standard", "-z").split("\0")
	for name in filter(None, untracked):
		if in_scope(name) and Path(name).is_file():
			with open(name, "rb") as handle:
				lines[name] = set(range(1, sum(1 for _ in handle) + 1))

	return {name: numbers for name, numbers in lines.items() if numbers and Path(name).is_file()}


def api(path, token, params=None, timeout=20):
	url = f"{HOST}/api/{path}"
	if params:
		url += "?" + urllib.parse.urlencode(params)

	request = urllib.request.Request(url)
	if token:
		request.add_header("Authorization", "Basic " + b64encode(f"{token}:".encode()).decode())

	with urllib.request.urlopen(request, timeout=timeout) as response:
		return json.load(response)


def server_is_up():
	try:
		return api("system/status", None, timeout=5).get("status") == "UP"
	except OSError, ValueError:
		return False


def token_is_valid(token):
	if not token:
		return False

	try:
		return api("authentication/validate", token, timeout=5).get("valid") is True
	except OSError, ValueError:
		return False


def require_hub_core_profiles(token):
	"""Skip unless the check project exists and uses the Hub Core profiles; this call never creates it."""
	try:
		found = api("qualityprofiles/search", token, {"project": PROJECT})["profiles"]
	except urllib.error.HTTPError as error:
		if error.code == 404:
			raise Skip(f"project {PROJECT} does not exist; {SETUP_NOTE}") from None
		raise

	used = {p["language"]: p["name"] for p in found}
	wrong = [
		f"{language} uses {used.get(language)!r}"
		for language, name in sorted(HUB_CORE_PROFILES.items())
		if used.get(language) != name
	]
	if wrong:
		raise Skip(f"project {PROJECT} does not use the Hub Core profiles ({', '.join(wrong)}); {SETUP_NOTE}")


def copy_sources(files, dest):
	for name in files:
		target = dest / name
		target.parent.mkdir(parents=True, exist_ok=True)
		shutil.copy2(name, target)


def scan(src):
	sources = ",".join(d for d in SOURCE_DIRS if (src / d).is_dir())
	SCANNER_CACHE.mkdir(parents=True, exist_ok=True)
	properties = {
		"sonar.host.url": HOST,
		"sonar.projectKey": PROJECT,
		"sonar.projectName": "Hub Core new-code check",
		"sonar.sources": sources,
		"sonar.tests": sources,
		"sonar.exclusions": EXCLUSIONS,
		"sonar.test.inclusions": TEST_INCLUSIONS,
		"sonar.test.exclusions": TEST_EXCLUSIONS,
		"sonar.python.version": "3.14",
		"sonar.sourceEncoding": "UTF-8",
		"sonar.scm.disabled": "true",
		# The scanner image keeps its work folder outside the mount unless told.
		"sonar.working.directory": "/usr/src/.scannerwork",
		# The lint step runs cargo clippy itself; the scan does not need its report.
		"sonar.rust.clippy.enabled": "false",
	}
	command = [
		"docker",
		"run",
		"--rm",
		"--network",
		"host",
		"--user",
		f"{os.getuid()}:{os.getgid()}",
		"-e",
		"SONAR_TOKEN",
		"-e",
		"SONAR_USER_HOME=/cache",
		"-v",
		f"{src}:/usr/src",
		"-v",
		f"{SCANNER_CACHE}:/cache",
		SCANNER_IMAGE,
		*(f"-D{key}={value}" for key, value in properties.items()),
	]

	try:
		result = subprocess.run(command, capture_output=True, text=True, timeout=SCAN_TIMEOUT)
	except subprocess.TimeoutExpired as error:
		raise Skip(f"the scan took longer than {SCAN_TIMEOUT // 60} minutes") from error

	if result.returncode != 0:
		tail = "\n".join((result.stdout + result.stderr).splitlines()[-15:])
		raise Skip(f"the scanner failed (exit {result.returncode}):\n{tail}\n")

	report = src / ".scannerwork/report-task.txt"
	values = dict(line.split("=", 1) for line in report.read_text().splitlines() if "=" in line)
	return values["ceTaskId"]


def wait_for_task(task_id, token):
	deadline = time.monotonic() + TASK_TIMEOUT

	while time.monotonic() < deadline:
		status = api("ce/task", token, {"id": task_id})["task"]["status"]
		if status == "SUCCESS":
			return
		if status in ("FAILED", "CANCELED"):
			raise Skip(f"SonarQube could not process the scan (task {task_id} {status})")
		time.sleep(3)

	raise Skip(f"SonarQube did not finish the scan in {TASK_TIMEOUT // 60} minutes")


def open_issues(token):
	issues, page = [], 1

	while True:
		params = {"componentKeys": PROJECT, "resolved": "false", "ps": 500, "p": page}
		body = api("issues/search", token, params)
		issues += body["issues"]
		if page * 500 >= min(body["paging"]["total"], 10_000):
			return issues
		page += 1


def blocking(issues, lines):
	prefix = PROJECT + ":"
	found = []

	for issue in issues:
		path = issue.get("component", "").removeprefix(prefix)
		line = issue.get("line")
		if line in lines.get(path, ()):
			found.append((path, line, issue["rule"], issue["message"]))

	return sorted(found)


def lock():
	LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
	handle = open(LOCK_FILE, "w")
	deadline = time.monotonic() + LOCK_TIMEOUT

	while True:
		try:
			fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
			return handle
		except BlockingIOError:
			if time.monotonic() > deadline:
				raise Skip("another check held the scan lock for 30 minutes") from None
			time.sleep(5)


def check(base, token):
	if not shutil.which("docker"):
		raise Skip("docker is not installed")

	lines = changed_lines(resolve_base(base))
	if not lines:
		print("sonar-new-code: no changed files in erp-app/ or rust/; nothing to scan.")
		return 0

	require_hub_core_profiles(token)

	started = time.monotonic()
	print(f"sonar-new-code: scanning {len(lines)} changed file(s) into project {PROJECT} ...")

	WORK_DIR.mkdir(parents=True, exist_ok=True)

	with lock(), tempfile.TemporaryDirectory(prefix="scan.", dir=WORK_DIR) as tmp:
		src = Path(tmp)
		copy_sources(lines, src)
		task_id = scan(src)
		wait_for_task(task_id, token)
		issues = open_issues(token)

	found = blocking(issues, lines)
	took = round(time.monotonic() - started)
	print(
		f"sonar-new-code: {len(issues) - len(found)} problem(s) in these files are on lines the branch did not change."
	)

	if not found:
		print(f"sonar-new-code: passed, no new problem on a changed line ({took}s).")
		return 0

	print(
		f"sonar-new-code: FAILED, the branch adds {len(found)} SonarQube problem(s) on changed lines ({took}s):"
	)
	for path, line, rule, message in found:
		print(f"{path}:{line} {rule} {message}")

	return 1


def run_under_kp_run():
	"""Run this script again with the token from the vault; skip when the vault cannot give it."""
	with tempfile.TemporaryDirectory(prefix="sonar-new-code.") as tmp:
		# kp-run exits 1 or 2 before it starts the script when the vault or keyring is not available,
		# which looks the same as "found problems"; the child touches this file to show it started.
		started = Path(tmp) / "started"
		env = {**os.environ, "SONAR_NEW_CODE_STARTED": str(started)}
		command = [str(KP_RUN), "-e", f"SONAR_TOKEN={KP_ENTRY}", "--", sys.executable, *sys.argv]
		code = subprocess.run(command, env=env).returncode

		if started.exists():
			return code

	warn_skip("kp-run could not read the SonarQube token from the vault")
	return 0


def main():
	parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
	parser.add_argument("--base", default="origin/main", help="branch to compare with (default origin/main)")
	args = parser.parse_args()

	started = os.environ.get("SONAR_NEW_CODE_STARTED")
	if started:
		Path(started).touch()

	if os.environ.get("GITHUB_ACTIONS") == "true":
		warn_skip("GitHub Actions cannot reach the local SonarQube")
		return 0

	if not server_is_up():
		warn_skip(f"SonarQube does not answer at {HOST}")
		return 0

	token = os.environ.get("SONAR_TOKEN", "").strip()
	if not token_is_valid(token):
		if KP_RUN.is_file() and "SONAR_NEW_CODE_STARTED" not in os.environ:
			return run_under_kp_run()

		warn_skip("no SonarQube token that the server accepts (SONAR_TOKEN is not set, or is wrong)")
		return 0

	os.chdir(git("rev-parse", "--show-toplevel").strip())

	try:
		return check(args.base, token)
	except Skip as reason:
		warn_skip(str(reason))
		return 0
	except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
		warn_skip(f"unexpected error: {error!r}")
		return 0


if __name__ == "__main__":
	sys.exit(main())
