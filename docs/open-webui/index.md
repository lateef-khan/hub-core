# Hub Core Open WebUI files

The Python files Hub Core gives every company's Open WebUI: the filters in
`template/hub/<open-webui>/filters/` (setup turns each one on for every model) and the tools in
`template/hub/<open-webui>/tools/`. How setup installs them, and `agents.yaml`, are in
[docs/rust/setup/index.md](../rust/setup/index.md). Their tests are in `tests/open-webui/`.

| Page | What it holds |
|---|---|
| [doc-router](doc-router.md) | The doc router: how it picks the docs a message needs, the `serves:` key of `agents.yaml`, its settings and LiteLLM |
| [doc-heads](doc-heads.md) | The doc head format the router reads (`tools`, `tools_any`, `parent`, `needs`, the pinned `core-` docs) and its check |
