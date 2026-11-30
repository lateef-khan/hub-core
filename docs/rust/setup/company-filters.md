# Company filters

A company's Open WebUI Filter (a Python `class Filter`) is the company's own code and lives in the
company's repository, in the folder `OPENWEBUI_SETUP_COMPANY_FILTERS` names (`open-webui/filters/`,
next to `open-webui/tools/`). Setup installs each file there as a filter that is on but not global,
and `filters: [<id>]` on an agent, where the id is the file name without `.py`, sets the filters of
that agent's model (`meta.filterIds`) and no other. The key is how setup owns the list: an agent
without it has none, and takes away one that an earlier run set. A name with no file in the folder
is a failed item for that agent, which is then not updated; the exit status is 1. Hub Core's own
filters in `hub_dir/filters/` stay global, are not named in `agents.yaml`, and an id is not used
by a Hub Core filter and a company one both.

The phone agent's Filter gets the warm-up message and its `caller_number` chat variable (see the
warm-up under the phone settings).
