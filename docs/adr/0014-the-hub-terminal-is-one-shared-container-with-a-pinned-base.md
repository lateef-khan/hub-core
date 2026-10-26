# The Hub terminal is one shared container with a pinned base

The admin agent needs to make Excel files and chart reports, which a model can only do by running code. Open WebUI's answer is Open Terminal. The base Open Terminal is one long-running container with no idle or per-chat cleanup (that is the paid Terminals orchestrator), its home folder is a volume that keeps everything, and its image lets a person install packages at will.

We run it as an opt-in service, off in Hub Core and turned on by a company in its own settings, for the groups of the agents that have `terminal: true` in `agents.yaml`, and nobody else. The rules for using it live in the terminal (the `AGENTS.md` and skills the image writes into its home folder at every start, which Open WebUI reads on every turn), not in each agent's prompt, so any agent that gets the terminal knows what to do.

The packages are a pinned list built into the image, in a folder the agent cannot write. A package that is missing, or a newer version of one, goes through `uv run --with` into a temporary environment that sits on top of the base one and is deleted every night, with each call logged. We chose this over installing into the base environment, which would make the next user's script depend on what the last one installed and let the list grow without end, and over starting blank, which would download pandas and its tree for every report. A nightly empty of the scratch folder and the uv cache is the reset; the cleanup is a job in the container because Open Terminal has none.

Finished reports go to an `outputs/` folder on the saved volume and are deleted after 90 days, because Open WebUI keeps no copy of a terminal's files and people want to go back to a report. The nightly job never touches `outputs/` before that age.

The container shares one user, not Open Terminal's multi-user mode, which is not a security boundary. The trust boundary is the group that may use the agent. The container has no company secrets or folders, a network with Open WebUI alone, and an egress filter that lets only the Python package index out.
