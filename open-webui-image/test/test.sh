#!/usr/bin/env bash
# Runs the built image with no network and checks what the doc router needs from it: the `requirements:`
# line of the doc router is already installed, so the `pip install` Open WebUI runs for it finds
# everything and downloads nothing, and LiteLLM imports with the Decisions call the router uses. Needs docker.
#
#   open-webui-image/test/test.sh <image>
set -euo pipefail

image="${1:?usage: test.sh <image>}"
here="$(cd "$(dirname "$0")" && pwd)"
router=("$here"/../../template/hub/*open-webui*/filters/doc_router.py)

fail() { echo "FAIL: $*" >&2; exit 1; }
pass() { echo "OK: $*"; }
step() { echo "== $*"; }

requirements="$(sed -n 's/^requirements: *//p' "${router[0]}" | tr ',' ' ')"
[ -n "$requirements" ] || fail "the doc router has no requirements: line"

step "pip finds every requirement of the doc router already installed, with no network and no index"
# shellcheck disable=SC2086 # the requirements are words
if ! output="$(docker run --rm --network none --entrypoint python "$image" -m pip install --no-index $requirements 2>&1)"; then
    fail "pip needs something from the network for: $requirements: $output"
fi
[[ "$output" == *"Requirement already satisfied"* ]] || fail "pip did not report the requirements as installed: $output"
[[ "$output" != *"Successfully installed"* ]] || fail "pip installed something: $output"
pass "$requirements is installed"

step "LiteLLM imports and has the Decisions call"
output="$(docker run --rm --network none --env LITELLM_LOCAL_MODEL_COST_MAP=True --entrypoint python "$image" -c 'import litellm; print(litellm.adecisions.__name__)' 2>&1)" \
    || fail "importing litellm: $output"
[[ "$output" == *adecisions ]] || fail "litellm has no adecisions: $output"
pass "litellm.adecisions is there"
