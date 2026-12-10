# CI

`.github/workflows/ci.yml` runs the fast checks on a pull request and on a push to `main`. It builds no
Docker image: the image builds were the slow part of a run. `release.yml` builds every image at a version
tag, runs each image's checks, and pushes the image only when they pass.

- [The runners](runners.md): the self-hosted runner and GitHub's runner, how each job picks one, how to
  switch with `CI_RUNNER` or the repository's visibility, what each costs, and what must be on before the
  repository goes public
- [Image privacy](images.md): the release check that every image is still private, and why an image's
  visibility is not the repository's
- [The Rust job](rust.md): why it runs in a container, its memory limit and its build cache

## Which jobs run

The `changes` job reads the files a pull request changed and turns on only the jobs whose areas changed.
Each pattern in its `patterns` list names the folders and files its job tests. A push to `main` runs
every job. A change to `ci.yml` runs every job.

## The jobs

- `image-scripts`: shellcheck on the image folders' scripts, Ruff (settings in `agno-image/pyproject.toml`)
  and the unit tests of the Agno image's app: the loader of the company's agents and `hub_agno`.
- `erp-app`:
  - The Python tests put a mock in place of the framework (`conftest.py`), so they need no bench and no
    site. The test packages are the `test` extra of `hub_erp`'s `pyproject.toml`; `release.yml` reads the
    same list.
  - `scripts/check-agno-pin.sh`: the ERP calls the AgentOS with Agno's own client, so both Agno pins must
    be one version.
  - Framework and ERP names: the mock accepts any name and Ruff does not read it, so an import of a name
    the pinned ERP lacks passed both. This step downloads the framework and the ERP source at the ops
    kit's pinned versions (files only), and Pyright reports each import or attribute that is not there.
    Names loaded from a string (`hooks.py`, `frappe.get_attr`) are not covered. The source stays in one
    folder in the runner user's real home, named by the two versions; any other folder there is deleted.
  - `npm run lint` guards the one door to the server (`template/hub/ci/data_calls.mjs`): no direct server
    call and no store of its own. `npm test` runs the Vitest tests of the Item Explorer grid and the
    Exploded View viewer.
  - The `frappe-ui` pages in `frontend/` have their own packages and tests.
  - The shop's finished good filter changes Webshop's product list script. Webshop's `version-16` branch
    has no tags, so the step loads its newest script with the filter in the runner's Chrome
    (`browser-check/shop_finished_good_filter.check.mjs`).
  - `npm run build` is what the framework's `bench build` runs for `hub_erp`.
- `rust`: see [docs/ci/rust.md](rust.md).
- `framework-packages`: builds the ERP image's Python packages in a virtual environment from the ops kit's pins, runs
  the app install recipe on the S3 app and `hub_erp`, and runs the framework's own DuckDB code on the override's
  duckdb (`tests/framework-packages/`, [Python packages in the ERP image](../erp-app/python-packages.md)).
- `open-webui-python`: the doc router filter and the doc check (`tests/open-webui/`), on Python 3.12 with
  the router's LiteLLM. The Decisions API is a stand-in on a local port.
- `ops-kit`: a company repo made from `copier.yml` and `template/` must parse, pass compose config, keep
  its names on `STACK_NAME`, pass the drift and version checks, and keep the company's files on an upgrade
  (`tests/ops-kit/self-test.sh`). It also tests `hub/ci/check-names.py`, Alloy's error filter on real log
  lines, and the ERP's `/api/ext` and `/ask-ai` addresses in nginx.

## The names check

`names.yml` checks the names rule (`template/hub/conventions/naming.md`) on the lines a pull request adds,
its commit messages, and its title and body. It runs again when the title or body is edited, so it has its
own workflow: an edit does not rerun `ci.yml`. It reads the title and body from the API, not from the
event: a rerun keeps the event of the first run, so it would check the old text after an edit.
