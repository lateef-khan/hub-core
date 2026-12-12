[doc("List the recipes.")]
default:
    @just --list agents

[doc("Write a new agent or workflow and its test in the ERP app erpnext/image/<app>/, and print its hub_erp_agents entry.")]
new app name kind="agent":
    ./agents.sh new {{quote(app)}} {{quote(name)}} {{quote(kind)}}

[doc("Run Agno on the local ERP with the agents' source of erpnext/image/, served again on each saved change.")]
dev:
    ./agents.sh dev

[doc("Run the agents' tests of every app, or of one, in the Agno image, with no network.")]
test app="":
    ./agents.sh test {{quote(app)}}

[doc("Check the agents of erpnext/image/ as the build does: the export, the import check and app.check, with no network.")]
check:
    ./agents.sh check

[no-cd]
[doc("Train an intent model from a JSONL of {text, label} lines, in the training image with no network. <out> gets model.onnx, tokenizer.json, head.json and held_out.jsonl. 1 iteration is a smoke run.")]
intent-train examples out iterations="10" held_out="":
    {{quote(source_directory() / "agents.sh")}} intent-train {{quote(examples)}} {{quote(out)}} {{quote(iterations)}} {{quote(held_out)}}

[no-cd]
[doc("Score <model>'s held_out.jsonl with the router's own classifier in the Agno image, and print each intent's thresholds; write puts them into <folder>/intents.yaml.")]
intent-eval folder model mode="show":
    {{quote(source_directory() / "agents.sh")}} intent-eval {{quote(folder)}} {{quote(model)}} {{quote(mode)}}

[no-cd]
[doc("Check <folder> with the models of <models> (intent/ and maybe yes_no/), then build the model image <image>: FROM scratch, /intent/ and /yes_no/ at its root.")]
intent-model-image folder models image:
    {{quote(source_directory() / "agents.sh")}} intent-model-image {{quote(folder)}} {{quote(models)}} {{quote(image)}}
