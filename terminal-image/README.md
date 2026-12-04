# terminal-image: the Hub terminal

Open Terminal ([open-webui/open-terminal](https://github.com/open-webui/open-terminal)) in one
container, with the Hub's pinned Python packages, its rules and a nightly clean. Open WebUI's admin
agent runs Python in it to make Excel files and chart reports. It is **off** until a company turns it
on. The release workflow pushes it as `ghcr.io/lateef-khan/hub-terminal:<version>`; compose runs it as
the `open-terminal` service (`hub/open-webui/compose.yaml`).

## Turn it on

Three things, in the company's own files:

1. `secrets/<env>.env`: `OPENWEBUI_TERMINAL_ENABLED=true`, and `OPENWEBUI_TERMINAL_API_KEY` (`just
   secrets init` generates it for a new file; for an older one, `hub/secrets/set.sh <env>
   OPENWEBUI_TERMINAL_API_KEY "$(openssl rand -hex 32)"`).
2. `open-webui/agents.yaml`: `terminal: true` on the admin agent, and only that agent, with
   `skills: [excel-and-charts]` (the recipes; see below). Its `groups` decide who may use the
   terminal: the connection is readable by exactly those groups.
3. `just open-webui up`, then `just open-webui setup`. The first starts the container (and says why it
   did not, when `OPENWEBUI_TERMINAL_API_KEY` is empty); the second adds the connection to Open WebUI
   and gives the agent's model the terminal. Setup gets the key only while
   `OPENWEBUI_TERMINAL_ENABLED` is `true`; with the switch off, an agent with `terminal: true` is a
   failed item of setup, not a link to a terminal that is not running.

To turn it off, remove `terminal: true` and run setup (the connection and the agent's terminal go),
then set `OPENWEBUI_TERMINAL_ENABLED` empty and run `just open-webui up` (the container stops; its home
folder stays).

## What it holds

- **Nothing of the company.** The one volume is its own home folder, `/home/user`. No secret and no
  company folder is mounted, and it is on a network with Open WebUI alone, not with the database, the
  hub program or the tunnel. Its only internet access is the Python package index (`pypi.org`,
  `files.pythonhosted.org`): an egress filter in Open Terminal's entrypoint drops everything else, after
  which the container gives up the capability it needed for that. `OPENWEBUI_TERMINAL_ALLOWED_DOMAINS`
  changes the list; `any` lifts the filter. It runs with memory, CPU and process limits.
- **The rules**, in `AGENTS.md`, written into the home folder at every start. Open WebUI reads
  `AGENTS.md` from the terminal's home folder on every turn of a chat that uses the terminal, so any
  agent that gets this terminal knows the rules. The agents' prompts say nothing about it. The home
  folder is a volume, so a file that was only in the image would never replace an older one: the start
  writes it again.
- **No skills.** The recipes for Excel files and charts are the skill `excel-and-charts`, and it is not
  in the terminal: every skill is kept in Open WebUI (`docs/rust/setup/skills.md`), and
  Hub Core ships this one with its Open WebUI files (`skills/excel-and-charts/`). The agent that has
  `terminal: true` lists it under `skills` in `agents.yaml`, which also turns on Open WebUI's skills
  tool for that agent; Open WebUI shows a terminal's own skills only to a model that has the tool on,
  so a skill kept in the terminal would depend on a setting of the agent.

## The Python packages

| | |
|---|---|
| Base list | `requirements.in` (pandas, numpy, openpyxl, XlsxWriter, matplotlib), pinned with `==`; `requirements.txt` is the whole tree, pinned, from `uv pip compile` (the command is in its header). Raising a version is a change to these two files and a new release |
| Where | `/opt/hub-python`, first on the path. Only root can write it, so the agent cannot change it |
| Missing, or a newer version is needed | `uv run --with "package==1.2.3" script.py`, or a PEP 723 block in the script. The packages go into a temporary environment (uv's cache, in the scratch folder) layered on the base one, and the base one does not change. `pip` is not in the image |
| Log | `uv` in the image is a small wrapper that writes each call, with the time, to `~/.hub-terminal/installs.log` (about 1 MB at most, one older file) and runs the real uv. The nightly clean prints the day's calls to the container's output, so they are in `just open-webui logs` and Docker's capped log |
| Growth | The cache and temporary environments live in `~/scratch`, which the nightly clean empties. While `~/scratch` is over `OPENWEBUI_TERMINAL_SCRATCH_MB` (2048) the wrapper refuses new `uv` calls until files are deleted or `uv cache clean` runs |

## Cleaning up

A nightly job in the container (`bin/hub-terminal-nightly`), at `OPENWEBUI_TERMINAL_RESET_HOUR` (UTC,
default 3):

- empties `~/scratch`: the work files, the uv cache and the temporary environments;
- deletes finished reports in `~/outputs` older than `OPENWEBUI_TERMINAL_OUTPUT_DAYS` (default 90);
- prints one line about what it did, and the day's `uv` calls.

It never touches `~/outputs` younger than that, `AGENTS.md` or the rest of the home folder.
The agent is told to save every finished report in `~/outputs` with a dated name and to tell the user
how long it is kept, so a person can come back to it. Open WebUI keeps no copy of a terminal's files
itself.

Logs are capped like the other services': in production the container's output goes through Docker's
`json-file` driver with the same size and file count (`compose.prod.yaml`), and Open Terminal's
per-command logs are at most 10 MB each and kept 7 days.

## Who shares it

One container, one user: everyone who may use the agent shares the home folder, the installs and the
reports. Open Terminal's multi-user mode is not a security boundary (its own README says so), so it is
not used. The group that may use the agent is the trust boundary. Attachments in the chat stay in Open
WebUI (the connection's upload mode is left at its default); the agent gets data from the chat and from
its tools, and writes it to a file itself.

## Build and test

```bash
docker build -f terminal-image/Dockerfile -t hub-terminal terminal-image
terminal-image/test/test.sh hub-terminal
```

`test.sh` starts the image as Open WebUI would use it and checks: it refuses to start without a key;
the home folder Open Terminal reports holds `AGENTS.md`; the base packages are the pinned
ones and cannot be changed; `uv run --with` gives one script another version and leaves the base alone;
only the package index is reachable; the recipe in Hub Core's skill `excel-and-charts` makes a workbook with a chart; the nightly
clean empties the scratch folder and deletes only reports older than 90 days. It needs docker, the
`NET_ADMIN` capability and PyPI. The release workflow runs it before it pushes; CI on a pull request
does not build the image.

Open Terminal is pinned in the `Dockerfile` (the `slim` image, which has no package installs at start:
the Hub's list is built in). To take a newer one, change the tag and run the test.
