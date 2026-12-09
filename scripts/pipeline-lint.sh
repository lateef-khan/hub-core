#!/usr/bin/env bash
# The no-mistakes lint step (.no-mistakes.yaml, commands.lint). It runs the linters CI runs, for the
# files this branch changed, the names check, then the SonarQube new-code check (scripts/sonar-new-code.py). It runs
# every check, prints what each one found, and fails when any of them fails.
#
# "Changed" means changed since the merge base with origin/main (main when there is no origin/main),
# including uncommitted and new files, so a fix round sees its own fix.
#
# A linter that is not installed is skipped with a warning, so a missing tool does not block the work.
#
#   scripts/pipeline-lint.sh
set -uo pipefail

cd "$(git rev-parse --show-toplevel)" || exit 2

base=origin/main
git rev-parse -q --verify "$base^{commit}" >/dev/null || base=main

# A shallow CI checkout has no base; the pipeline always fetches it before this step.
if ! merge_base="$(git merge-base "$base" HEAD 2>/dev/null)"; then
	echo "pipeline-lint: WARNING, no merge base with $base, so no changed files are known; lint skipped." >&2
	exit 0
fi

mapfile -t changed < <(
	{
		git diff --name-only --diff-filter=AMR "$merge_base" --
		git ls-files --others --exclude-standard
	} | sort -u
)

failed=()

run() {
	local name="$1"
	shift

	echo "== $name"
	"$@" || failed+=("$name")
}

has_tool() {
	command -v "$1" >/dev/null || { echo "pipeline-lint: WARNING, $1 is not installed; $2 skipped." >&2; return 1; }
}

python=()
agno_python=()
shell=()
rust=false
frontend=false

for file in "${changed[@]}"; do
	[ -f "$file" ] || continue

	case "$file" in
		erp-app/hub_erp/*.py) python+=("${file#erp-app/hub_erp/}") ;;
		agno-image/*.py) agno_python+=("${file#agno-image/}") ;;
		template/hub/ci/data_calls.mjs | erp-app/hub_erp/*.js | erp-app/hub_erp/*.mjs | erp-app/hub_erp/*.vue | erp-app/hub_erp/*.html) frontend=true ;;
		rust/*) rust=true ;;
	esac

	case "$file" in
		*.sh) shell+=("$file") ;;
		*) head -n 1 -- "$file" | grep -qE '^#!.*[/ ](ba|da)?sh$' && shell+=("$file") ;;
	esac
done

# CI's erp-app job: "Format and lint", with hub_erp's own Ruff settings.
if ((${#python[@]})) && has_tool ruff "Ruff"; then
	run "ruff format" env -C erp-app/hub_erp ruff format --check -- "${python[@]}"
	run "ruff check" env -C erp-app/hub_erp ruff check -- "${python[@]}"
fi

# CI's image-scripts job: "Format and lint the Agno app", with the Agno image's own Ruff settings.
if ((${#agno_python[@]})) && has_tool ruff "Ruff"; then
	run "ruff format (agno)" env -C agno-image ruff format --check -- "${agno_python[@]}"
	run "ruff check (agno)" env -C agno-image ruff check -- "${agno_python[@]}"
fi

# CI's erp-app job: "JavaScript lint and tests", the guard of the one door to the server (template/hub/ci/data_calls.mjs).
if $frontend && has_tool node "the data call guard"; then
	run "data calls" env -C erp-app/hub_erp node ../../template/hub/ci/data_calls.mjs hub_erp frontend/src
fi

# CI's rust job: rustfmt and clippy for the whole workspace, two build jobs (little free memory).
# The build output is kept between runs, so only the first run builds everything.
if $rust && has_tool cargo "cargo fmt and clippy"; then
	export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-$HOME/.cache/no-mistakes-target/hub-core-lint}"
	run "cargo fmt" env -C rust cargo fmt --check
	run "cargo clippy" env -C rust cargo clippy --all-targets -j 2 -- -D warnings
fi

# CI shellchecks each image's scripts and the ops kit's; this checks every changed shell script.
if ((${#shell[@]})) && has_tool shellcheck "ShellCheck"; then
	run "shellcheck" shellcheck -- "${shell[@]}"
fi

# The names rule (template/hub/conventions/naming.md) on the lines this branch adds and its commit messages.
# CI runs it too, with the PR title and body (.github/workflows/names.yml).
run "names" python3 template/hub/ci/check-names.py --base "$base"

run "sonar-new-code" scripts/sonar-new-code.py --base "$base"

if ((${#failed[@]})); then
	echo "pipeline-lint: FAILED: ${failed[*]}" >&2
	exit 1
fi

echo "pipeline-lint: passed."
