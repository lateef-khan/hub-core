#!/usr/bin/env bash
# The no-mistakes lint step (.no-mistakes.yaml, commands.lint). It runs the linters CI runs, for the
# files this branch changed, the docs checks (docs/CLAUDE.md), then the SonarQube new-code check
# (scripts/sonar-new-code.py). It runs every check, prints what each one found, and fails when any of
# them fails.
#
# "Changed" means changed since the merge base with origin/main (main when there is no origin/main),
# including uncommitted and new files, so a fix round sees its own fix.
#
# A linter that is not installed is skipped with a warning, so a missing tool does not block the work.
# The docs' link check is the one exception: with neither Docker nor lychee it fails, so a broken link
# never slips through unchecked.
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

# The docs' links (docs/CLAUDE.md): every local link and #anchor in docs/, GLOSSARY.md and every README.md
# and CLAUDE.md, with no web request. lychee runs from its pinned official image, so nothing is installed by
# hand on a laptop or a GitHub runner; a lychee on the PATH is used when Docker is not there.
LYCHEE_IMAGE=lycheeverse/lychee:0.24.2@sha256:e2d19e57cf6ab037026f20b8e449a1f30d9d7f81eef4194763aab2eab20bd28d

doc_links() {
	local inputs=() file args

	while IFS= read -r -d '' file; do
		[ -f "$file" ] && inputs+=("$file")
	done < <(git ls-files -z --cached --others --exclude-standard -- 'docs/*.md' GLOSSARY.md '*README.md' '*CLAUDE.md' ':!.claude/**' ':!**/node_modules/**' | sort -zu)

	args=(--offline --include-fragments --no-progress -- "${inputs[@]}")

	if command -v docker >/dev/null && docker info >/dev/null 2>&1; then
		docker run --rm --user "$(id -u):$(id -g)" -v "$PWD:/input:ro" -w /input "$LYCHEE_IMAGE" "${args[@]}"
	elif command -v lychee >/dev/null; then
		lychee "${args[@]}"
	else
		echo "pipeline-lint: the docs link check cannot run: it needs Docker (it runs $LYCHEE_IMAGE) or lychee on the PATH, and neither is there." >&2
		return 1
	fi
}

python=()
shell=()
rust=false
frontend=false

for file in "${changed[@]}"; do
	[ -f "$file" ] || continue

	case "$file" in
		erp-app/hub_erp/*.py) python+=("${file#erp-app/hub_erp/}") ;;
		erp-app/hub_erp/*.js | erp-app/hub_erp/*.mjs | erp-app/hub_erp/*.vue | erp-app/hub_erp/*.html) frontend=true ;;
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

# CI's erp-app job: "JavaScript lint and tests", the guard of the one door to the server (lint/data_calls.mjs).
if $frontend && has_tool node "the data call guard"; then
	run "data calls" env -C erp-app/hub_erp node lint/data_calls.mjs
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

# The docs tree (docs/CLAUDE.md): a doc the branch adds or changes holds at most 1,000 words, and every
# doc has a link from its parent index.md.
run "docs length and orphans" scripts/docs-check.py --base "$base" --limit 1000

run "docs links" doc_links

run "sonar-new-code" scripts/sonar-new-code.py --base "$base"

if ((${#failed[@]})); then
	echo "pipeline-lint: FAILED: ${failed[*]}" >&2
	exit 1
fi

echo "pipeline-lint: passed."
