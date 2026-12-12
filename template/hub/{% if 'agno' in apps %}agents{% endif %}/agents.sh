#!/usr/bin/env bash
set -euo pipefail

usage="usage: agents.sh new <app> <name> [agent|workflow] | dev | test [app] | check | intent-train <examples> <out> [iterations] [held_out] | intent-eval <folder> <model> [show|write] | intent-model-image <folder> <models> <image>"
here="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$here/../.." && pwd)"
image_dir="$root/erpnext/image"

erp() {
    (cd "$root/erpnext" && just --evaluate "$1")
}

apps_with_agents() {
    local app

    for app in $(erp site_apps); do
        if [ -d "$image_dir/$app/$app/agents" ]; then
            echo "$app"
        fi
    done
}

source_mounts() {
    local app

    for app in "$@"; do
        printf '%s\n' --volume "$image_dir/$app/$app/agents:/srv/agno/apps/$app/agents:ro"
    done
}

agno_image() {
    local image

    image="$(erp HUB_AGNO_IMAGE)"

    if ! docker image inspect "$image" >/dev/null 2>&1; then
        echo "There is no Agno image $image yet. Build it: just erpnext up" >&2
        exit 1
    fi

    echo "$image"
}

new() {
    local app="${1:?$usage}" name="${2:?$usage}" kind="${3:-agent}"
    local package="${name//-/_}"
    local app_dir="$image_dir/$app/$app"
    local agents="$app_dir/agents"
    local folder="$agents/$package"
    local title="${name//[-_]/ }" class="" word
    title="${title^}"

    for word in ${package//_/ }; do
        class+="${word^}"
    done

    if ! [[ "$name" =~ ^[a-z][a-z0-9_-]*$ ]]; then
        echo "The name '$name' must be lowercase letters, digits, - and _, starting with a letter: the ERP calls the agent by it." >&2
        exit 1
    fi

    if [ "$kind" != agent ] && [ "$kind" != workflow ]; then
        echo "The kind is agent or workflow, not '$kind'." >&2
        exit 1
    fi

    if [ ! -d "$app_dir" ]; then
        echo "erpnext/image/$app/$app/ is missing. An agent lives in the Python package of the company's ERP app, in erpnext/image/." >&2
        exit 1
    fi

    if [ -e "$folder" ]; then
        echo "erpnext/image/$app/$app/agents/$package/ is there already." >&2
        exit 1
    fi

    mkdir -p "$folder/__tests__"

    if [ ! -f "$agents/__init__.py" ]; then
        printf '"""The agents of %s: one package for each entry of hub_erp_agents in hooks.py, which Agno serves."""\n' "$app" > "$agents/__init__.py"
    fi

    if [ "$kind" = agent ]; then
        cat > "$folder/__init__.py" <<PYTHON
"""$title: the entry '$name' of hub_erp_agents. It imports no ERP code: it reaches the ERP through its tools, such as
erp_tools(["get_document"]) of hub_agno."""

from agno.agent import Agent

from hub_agno import company_model

AGENT = Agent(
	id="$name",
	name="$title",
	model=company_model(),
	instructions=(
		"Say what the agent does. "
		"When the person says 'this' or 'this record', read the record of the page they have open "
		"(it is in your context) with your ERP tools."
	),
)
PYTHON
        cat > "$folder/__tests__/test_$package.py" <<PYTHON
"""$title answers with what its model says."""

import unittest
from unittest.mock import patch

from hub_agno import fake_model

from $app.agents.$package import AGENT


class Test${class}(unittest.TestCase):
	def test_it_answers_with_what_the_model_says(self) -> None:
		with fake_model("Done.") as model, patch.object(AGENT, "model", model):
			run = AGENT.run("Start.")

		self.assertEqual(run.content, "Done.")
PYTHON
    else
        cat > "$folder/__init__.py" <<PYTHON
"""$title: the entry '$name' of hub_erp_agents, a workflow. Each step runs once and fails the run on an error. It
imports no ERP code: it reaches the ERP through its tools, such as erp_tools(["get_document"]) of hub_agno."""

from agno.agent import Agent
from agno.workflow import HumanReview, Step, Workflow

from hub_agno import company_model

writer = Agent(
	id="$name-writer",
	name="Writer",
	model=company_model(),
	instructions="Say what the step does.",
)

WORKFLOW = Workflow(
	id="$name",
	name="$title",
	steps=[Step(name="write", agent=writer, max_retries=0, human_review=HumanReview(on_error="fail"))],
)
PYTHON
        cat > "$folder/__tests__/test_$package.py" <<PYTHON
"""$title runs its step and ends with what the step's model says."""

import unittest
from unittest.mock import patch

from hub_agno import fake_model

from $app.agents.$package import WORKFLOW, writer


class Test${class}(unittest.TestCase):
	def test_it_ends_with_what_the_model_says(self) -> None:
		with fake_model("Done.") as model, patch.object(writer, "model", model):
			run = WORKFLOW.run("Start.")

		self.assertEqual(run.content, "Done.")
PYTHON
    fi

    echo "Wrote erpnext/image/$app/$app/agents/$package/ and its test."
    echo
    echo "Add its entry to hub_erp_agents in erpnext/image/$app/$app/hooks.py:"
    echo
    echo "hub_erp_agents = ["
    echo "    {\"name\": \"$name\", \"module\": \"$app.agents.$package\", \"kind\": \"$kind\"},"
    echo "]"
    echo
    echo "Then: just erpnext up. It makes the agent's ERP user and key, and builds it into the Agno image."

    if [ -f "$image_dir/$app/pyproject.toml" ] && ! grep -qF -- '--ignore-glob=*/agents/*' "$image_dir/$app/pyproject.toml"; then
        echo
        echo "The app's pytest would collect the agents' tests, which need Agno. Add this to [tool.pytest.ini_options] in erpnext/image/$app/pyproject.toml:"
        echo
        echo 'addopts = "--ignore-glob=*/agents/*"'
    fi
}

run_tests() {
    local only="${1:-}" image app failed=() modules=() file module
    local -a mounts

    if [ -n "$only" ] && [ ! -d "$image_dir/$only/$only/agents" ]; then
        echo "erpnext/image/$only/$only/agents/ is missing: $only has no agents." >&2
        exit 1
    fi

    image="$(agno_image)"

    for app in ${only:-$(apps_with_agents)}; do
        modules=()

        while IFS= read -r file; do
            module="${file%.py}"
            modules+=("$app.agents.${module//\//.}")
        done < <(cd "$image_dir/$app/$app/agents" && find . -path '*/__tests__/test_*.py' -printf '%P\n' | sort)

        if [ "${#modules[@]}" -eq 0 ]; then
            echo "== $app: no test"
            continue
        fi

        echo "== $app"
        mapfile -t mounts < <(source_mounts "$app")

        if ! docker run --rm --network none --env PYTHONDONTWRITEBYTECODE=1 "${mounts[@]}" \
            --workdir /srv/agno/apps "$image" python -m unittest "${modules[@]}"; then
            failed+=("$app")
        fi
    done

    if [ "${#failed[@]}" -gt 0 ]; then
        echo "The agents' tests failed for: ${failed[*]}" >&2
        exit 1
    fi
}

check() {
    local erp_image image app
    local -a erp_mounts=()

    erp_image="$(erp HUB_APP_IMAGE)"

    if ! docker image inspect "$erp_image" >/dev/null 2>&1; then
        echo "There is no ERP image $erp_image yet. Build it: just erpnext up" >&2
        exit 1
    fi

    image="$(agno_image)"
    work="$(mktemp -d)"
    trap 'rm -rf "$work"' EXIT

    for app in $(erp site_apps); do
        if [ -d "$image_dir/$app/$app" ]; then
            erp_mounts+=(--volume "$image_dir/$app:/home/frappe/frappe-bench/apps/$app:ro")
        fi
    done

    docker run --rm --network none --entrypoint sh --env PYTHONDONTWRITEBYTECODE=1 ${erp_mounts[@]+"${erp_mounts[@]}"} \
        "$erp_image" -c 'env/bin/python -m hub_erp.ai_agents.export /tmp/agno --apps "$1" >&2 && tar -C /tmp/agno -cf - .' \
        export "$(erp site_apps)" | tar -xf - -C "$work"

    if ! docker run --rm --network none --env PYTHONDONTWRITEBYTECODE=1 \
        --volume "$work/agents.json:/srv/agno/agents.json:ro" --volume "$work/apps:/srv/agno/apps:ro" \
        "$image" sh -c 'python -m app.import_check && python -m app.check'; then
        if [ -s "$work/requirements.txt" ]; then
            echo "A package that is new in the agents group of pyproject.toml reaches the Agno image with its next build: just erpnext up" >&2
        fi
        exit 1
    fi
}

dev() {
    local app
    local -a apps

    compose="$(erp dev)"
    mapfile -t apps < <(apps_with_agents)
    agno_image >/dev/null

    if [ -z "$(cd "$root/erpnext" && just --command bash -c "$compose ps --quiet backend")" ]; then
        echo "The local ERP is not running. Start it: just erpnext up" >&2
        exit 1
    fi

    (cd "$root/erpnext" && just _agno dev)
    (cd "$root/erpnext" && just --command bash -c "$compose stop agno")
    trap '(cd "$root/erpnext" && just --command bash -c "$compose up --detach agno") && echo "Agno runs its built image again. just erpnext up builds your change into it."' EXIT

    local volumes=""

    for app in ${apps[@]+"${apps[@]}"}; do
        volumes+=" --volume $(printf '%q' "$image_dir/$app/$app/agents:/srv/agno/apps/$app/agents:ro")"
    done

    echo "Agno serves the agents of ${apps[*]:-no app} from erpnext/image/, and serves a saved change about 2 s later. A new entry, or a change to hooks.py: just erpnext up, then this again. Ctrl-C stops it."
    (cd "$root/erpnext" && just --command bash -c "$compose run --rm --no-deps --use-aliases$volumes agno uvicorn app.main:app --host 0.0.0.0 --port 7777 --reload --reload-dir /srv/agno/apps")
}

existing() {
    if [ ! -e "$1" ]; then
        echo "$1 is missing." >&2
        exit 1
    fi

    realpath -- "$1"
}

intent_train() {
    local examples out iterations="${3:-10}" held_out="${4:-}"
    local -a mounts extra=()

    examples="$(existing "${1:?$usage}")"
    out="$(realpath -m -- "${2:?$usage}")"
    mkdir -p "$out"
    mounts=(--volume "$examples:/in/examples.jsonl:ro" --volume "$out:/out")

    if [ -n "$held_out" ]; then
        held_out="$(existing "$held_out")"
        mounts+=(--volume "$held_out:/in/held_out.jsonl:ro")
        extra=(--held-out /in/held_out.jsonl)
    fi

    echo "Building the training image (the first build downloads torch and the base model)."
    docker build --quiet --tag hub-intent-training:local "$here/intent-training" >/dev/null
    docker run --rm --network none --user "$(id -u):$(id -g)" "${mounts[@]}" hub-intent-training:local \
        /in/examples.jsonl /out --iterations "$iterations" ${extra[@]+"${extra[@]}"}
}

intent_eval() {
    local folder model mode="${3:-show}" access=ro image
    local -a flags=()

    folder="$(existing "${1:?$usage}")"
    model="$(existing "${2:?$usage}")"

    case "$mode" in
        show) ;;
        write) access=rw && flags=(--write) ;;
        *) echo "The mode is show or write, not '$mode'." >&2 && exit 1 ;;
    esac

    if [ ! -f "$model/held_out.jsonl" ]; then
        echo "$model/held_out.jsonl is missing: train the model with just agents intent-train first." >&2
        exit 1
    fi

    image="$(agno_image)"
    docker run --rm --network none --user "$(id -u):$(id -g)" --env PYTHONDONTWRITEBYTECODE=1 --env HOME=/tmp \
        --volume "$folder:/in/folder:$access" --volume "$model:/in/model:ro" \
        "$image" python -m app.intent_thresholds /in/folder /in/model /in/model/held_out.jsonl ${flags[@]+"${flags[@]}"}
}

intent_model_image() {
    local folder models tag="${3:?$usage}" image name file

    folder="$(existing "${1:?$usage}")"
    models="$(existing "${2:?$usage}")"
    image="$(agno_image)"

    docker run --rm --network none --env PYTHONDONTWRITEBYTECODE=1 \
        --volume "$folder:/in/folder:ro" --volume "$models:/in/models:ro" \
        "$image" python -m app.intent_check /in/folder --models /in/models

    stage="$(mktemp -d)"
    trap 'rm -rf "$stage"' EXIT

    for name in intent yes_no; do
        if [ -d "$models/$name" ]; then
            mkdir "$stage/$name"

            for file in model.onnx tokenizer.json head.json; do
                cp "$models/$name/$file" "$stage/$name/$file"
            done
        fi
    done

    printf 'FROM scratch\nCOPY . /\n' | docker build --quiet --provenance=false --sbom=false --tag "$tag" --file - "$stage" >/dev/null
    echo "Built $tag: $(cd "$stage" && find . -type f -printf '/%P\n' | sort | paste -sd ' ')"
    echo "It holds the company's models: push it only to a private registry (docker push $tag)."
}

case "${1:-}" in
    new) shift && new "$@" ;;
    dev) dev ;;
    test) shift && run_tests "$@" ;;
    check) check ;;
    intent-train) shift && intent_train "$@" ;;
    intent-eval) shift && intent_eval "$@" ;;
    intent-model-image) shift && intent_model_image "$@" ;;
    *) echo "$usage" >&2 && exit 1 ;;
esac
