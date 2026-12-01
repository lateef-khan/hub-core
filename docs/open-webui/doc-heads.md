# The doc head format

The [doc router](doc-router.md) reads the head of each doc: the YAML between the doc's first two `---` lines.
This page is the contract between a company's docs and Hub Core. How a doc's id comes from its path, and the
`name:` and `description:` keys, are in [docs/rust/setup.md](../rust/setup.md), "Skills and pinned parts".

```markdown
---
name: service-parts
description: Parts and part numbers. Use it for a part, a part number or a price.
parent: service
needs: [machine-numbers]
tools: [search_parts]
---
```

## The keys the router reads

| Key | Meaning |
|---|---|
| `description` | The text of the router's question about the doc. Write what the doc is for and when it is needed |
| `tools: [..]` | The agent must have every one of these tools. `tools: []` means every agent may use the doc |
| `tools_any: [..]` | The agent must have at least one of these tools. A doc may have both keys |
| `parent` | The id of the folder's own doc (its `index.md`), when the folder has one. A folder's own doc names the folder above, when that folder has one |
| `needs: [..]` | Doc ids that load with this doc |
| `agents: [..]` | Optional. Only the agents named here use the doc. A doc without it is for every agent. It limits the [check](#the-check) only: the router asks about the docs a person may read, and an agent's `skills:` and `pinned:` say which those are |

A tool is a function name: a tool listed under `tools:` in `agents.yaml`, or a method of a Python tool's
`Tools` class.

Every other key is left to the model.

A doc whose head has neither `tools:` nor `tools_any:` is never asked about. Hub Core's own skills are this
kind. The model reads such a doc itself, with `view_skill`.

A doc whose head is not YAML, whose `tools:`, `tools_any:` or `needs:` is not a list of names, or whose
`parent:` is not a name, is never asked about either. The router logs its id and goes on with the other docs.

## Pinned docs

A doc whose id starts with `core-` (the folder `docs/core/`) is a pinned part. An agent lists it under
`pinned:`, so its text is in the prompt from the first turn. The router never asks about it.

## The check

`just open-webui docs-check` runs `hub/open-webui/docs_check.py` on the company's `agents.yaml` and its docs
folder. It prints one line for each problem and exits 1 when there is one. It reads files only. It needs
`python3` with PyYAML and pydantic. A company's own test can call `problems(Path("agents.yaml"))` instead.

It loads the router's own rules from `filters/doc_router.py`, so the check and the router cannot drift apart.
For each doc whose head names `tools:` or `tools_any:`, it checks that:

- `tools`, `tools_any`, `needs` and `agents` are lists of names;
- every doc in `needs:` exists, and every name in `agents:` is an agent in `agents.yaml`;
- `parent` names the folder's own doc, as above.

For each agent with `serves:`, it checks that:

- the agent lists, under `skills:` or `pinned:`, every doc it may use. Open WebUI lets a person read only the
  docs their agents list, and the router asks only about docs the person may read. A doc whose head has
  `agents:` is used only by the agents it names, so an agent it does not name needs no line for it;
- the agent lists no doc whose tools it lacks;
- the agent may use every doc that a doc it may use needs, so a doc it needs is not limited to other agents.

A pinned `core-` doc is left out of these agent checks. Setup checks the rest: a listed name with no doc,
and a doc with no description.
