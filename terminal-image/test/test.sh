#!/usr/bin/env bash
# Runs the built image as Open WebUI would use it, and checks what the admin agent relies on:
# the rules and skill are written at start, the base packages are the pinned ones and cannot be
# changed, `uv run --with` gives one script another version, the egress filter lets only the package
# index through, the Excel recipe of the skill works, and the nightly clean empties the scratch
# folder and deletes old reports and nothing else. Needs docker and internet access to PyPI.
#
#   terminal-image/test/test.sh <image>
set -euo pipefail

image="${1:?usage: test.sh <image>}"
here="$(cd "$(dirname "$0")/.." && pwd)"
name="hub-terminal-test-$$"
key=test-key
trap 'docker rm -f "$name" >/dev/null 2>&1 || true; docker volume rm -f "$name" >/dev/null 2>&1 || true' EXIT

fail() { echo "FAIL: $*" >&2; exit 1; }
pass() { echo "OK: $*"; }

# A command in the container as the terminal user, and the same through Open Terminal's own API,
# which is how Open WebUI runs the agent's commands.
as_user() { docker exec -u user "$name" sh -c "$1"; }
via_api() {
    docker exec -i "$name" sh -c "curl -s -m 180 -X POST 'localhost:8000/execute?wait=170' -H 'Authorization: Bearer $key' -H 'Content-Type: application/json' -d @-" \
        <<<"$(jq -n --arg command "$1" '{command: $command}')" | jq -r '.output | map(.data // .) | join("")' | tr -d '\r'
}

step() { echo "== $*"; }

step "It refuses to start without an API key"
if docker run --rm "$image" run >/dev/null 2>&1; then fail "the container started without OPEN_TERMINAL_API_KEY"; fi
pass "no key, no start"

step "Start"
docker run -d --name "$name" --cap-add NET_ADMIN -e "OPEN_TERMINAL_API_KEY=$key" \
    -e HUB_TERMINAL_OUTPUT_DAYS=90 -v "$name:/home/user" "$image" >/dev/null
for _ in $(seq 60); do
    if docker exec "$name" curl -sf -m 2 localhost:8000/health >/dev/null 2>&1; then break; fi
    sleep 1
done
docker exec "$name" curl -sf -m 2 localhost:8000/health >/dev/null || fail "Open Terminal does not answer /health"
pass "Open Terminal answers /health"

step "The rules and the skill are in the home folder, and Open Terminal lists the skill"
# Open WebUI asks the terminal where the home folder is, then reads AGENTS.md from it.
home="$(docker exec "$name" curl -s -m 5 localhost:8000/files/cwd -H "Authorization: Bearer $key" | jq -r .home)"
[ "$home" = /home/user ] || fail "Open Terminal says the home folder is $home"
docker exec "$name" curl -s -m 5 "localhost:8000/files/read?path=$home/AGENTS.md" -H "Authorization: Bearer $key" \
    | grep -q 'kept for 90 days' || fail "AGENTS.md cannot be read from the home folder, or does not say 90 days"
skills="$(docker exec "$name" curl -s -m 5 localhost:8000/skills -H "Authorization: Bearer $key" | jq -r '.[].name')"
[ "$skills" = excel-and-charts ] || fail "skills listed: $skills"
pass "AGENTS.md and the skill excel-and-charts"

step "The agent's shell uses the pinned base packages"
pinned="$(grep -E '^(pandas|numpy|openpyxl|xlsxwriter|matplotlib)==' "$here/requirements.txt" | sort)"
seen="$(via_api 'uv pip list --format freeze 2>/dev/null' | grep -iE '^(pandas|numpy|openpyxl|xlsxwriter|matplotlib)==' | tr '[:upper:]' '[:lower:]' | sort)"
[ "$pinned" = "$seen" ] || fail "base packages differ from requirements.txt:
$pinned
---
$seen"
pass "the base packages are the pinned ones"

step "The base environment cannot be changed"
if via_api 'uv pip install requests==2.32.3 >/dev/null 2>&1 && echo changed' | grep -q changed; then
    fail "the agent could install into the base environment"
fi
pass "installing into the base environment is refused"

step "uv run --with gives one script another version and leaves the base alone"
version="$(via_api 'cd ~/scratch && printf "import pandas, openpyxl\nprint(pandas.__version__, openpyxl.__version__)\n" > v.py && uv run --with pandas==2.2.3 v.py 2>/dev/null')"
[ "$version" = "2.2.3 3.1.5" ] || fail "uv run --with printed: $version"
base="$(via_api 'python -c "import pandas; print(pandas.__version__)"')"
[ "$base" = "2.3.3" ] || fail "the base pandas is now: $base"
as_user 'grep -q "uv run --with pandas==2.2.3" ~/.hub-terminal/installs.log' || fail "the install log has no line for the uv run"
pass "pandas 2.2.3 for the script, 2.3.3 in the base, and the call is logged"

step "The egress filter lets the package index through and nothing else"
as_user 'curl -s -m 10 -o /dev/null https://pypi.org/simple/' || fail "pypi.org is not reachable"
if as_user 'curl -s -m 6 -o /dev/null https://example.com'; then fail "example.com is reachable"; fi
pass "pypi.org yes, example.com no"

step "A full scratch folder stops uv"
# $HOME is the container user's, so it stays unexpanded here.
# shellcheck disable=SC2016
as_user 'dd if=/dev/zero of="$HOME/scratch/big" bs=1M count=3 2>/dev/null'
if docker exec -u user -e HUB_TERMINAL_SCRATCH_MB=2 "$name" uv --version >/dev/null 2>&1; then fail "uv ran with the scratch folder over its limit"; fi
as_user 'rm ~/scratch/big'
pass "uv stops when the scratch folder is over the limit"

step "The Excel recipe of the skill works"
as_user 'mkdir -p ~/outputs'
# The first python block of the skill: the pandas and XlsxWriter recipe.
recipe="$(awk '/^```python/{n++; on=1; next} /^```/{on=0; next} on && n==1{print}' "$here/skills/excel-and-charts/SKILL.md")"
[ -n "$recipe" ] || fail "no recipe found in SKILL.md"
docker exec -i -u user "$name" python - <<<"$recipe" || fail "the recipe failed"
as_user 'python -c "import zipfile; assert \"xl/charts/chart1.xml\" in zipfile.ZipFile(\"/home/user/outputs/2026-10-25-sales.xlsx\").namelist()"' || fail "the workbook has no chart"
sheets="$(as_user 'python -c "import openpyxl; b=openpyxl.load_workbook(\"/home/user/outputs/2026-10-25-sales.xlsx\"); print(b.sheetnames, b[\"Sales\"].max_row)"')"
[ "$sheets" = "['Sales'] 4" ] || fail "the workbook reads: $sheets"
pass "a workbook with one sheet, a header and three rows, and a chart"

step "The nightly clean empties scratch and deletes reports older than 90 days, and nothing else"
as_user 'echo work > ~/scratch/work.txt; touch -d "100 days ago" ~/outputs/old.xlsx; touch -d "89 days ago" ~/outputs/recent.xlsx; echo note > ~/notes.txt'
docker exec -u user -e HUB_TERMINAL_OUTPUT_DAYS=90 "$name" /usr/local/lib/hub-terminal/hub-terminal-nightly once >/dev/null
as_user 'test ! -e ~/scratch/work.txt' || fail "scratch was not emptied"
as_user 'test ! -e ~/outputs/old.xlsx' || fail "a 100-day-old report is still there"
as_user 'test -e ~/outputs/recent.xlsx && test -e ~/outputs/2026-10-25-sales.xlsx && test -e ~/notes.txt && test -e ~/AGENTS.md' || fail "the clean deleted something it must keep"
as_user 'test -d ~/scratch' || fail "the scratch folder itself is gone"
pass "old report and scratch gone; recent report, notes and rules kept"

step "The uv calls are printed once, then the log moves aside"
as_user 'uv --version >/dev/null; test -s ~/.hub-terminal/installs.log'
out="$(docker exec -u user "$name" /usr/local/lib/hub-terminal/hub-terminal-nightly once)"
grep -q 'uv --version' <<<"$out" || fail "the clean did not print the log: $out"
as_user 'test ! -s ~/.hub-terminal/installs.log' || fail "the log was not moved aside"
pass "log printed and rotated"

echo "All checks passed."
