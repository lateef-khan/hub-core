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
