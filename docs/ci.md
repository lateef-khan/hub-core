# CI

`.github/workflows/ci.yml` runs the fast checks on a pull request and on a push to `main`. It builds no
Docker image: the image builds were the slow part of a run. `release.yml` builds every image at a version
tag, runs each image's checks, and pushes the image only when they pass.

## The runner

Every job runs on one self-hosted runner, `hubcore-lab`. It is a production server: the company's ERP
and other programs run on the same machine. So:

- Each job first points `HOME` and `TMPDIR` into the job's own temp folder. The runner clears that folder
  at the start of the next job, so no tool keeps state between jobs. setup-python's interpreter is in the
  runner's shared tool cache, so a job installs packages into a venv in its temp folder.
- The Rust job is the one exception: it keeps a build cache (see [The Rust job](#the-rust-job)).
- A newer run on the same branch or pull request cancels an older one. CI only tests and publishes
  nothing, so this is safe on `main` too. `release.yml` is not in this group.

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
- `rust`: see [The Rust job](#the-rust-job).
- `open-webui-python`: the doc router filter and the doc check (`tests/open-webui/`), on Python 3.12 with
  the router's LiteLLM. The Decisions API is a stand-in on a local port.
- `ops-kit`: a company repo made from `copier.yml` and `template/` must parse, pass compose config, keep
  its names on `STACK_NAME`, pass the drift and version checks, and keep the company's files on an upgrade
  (`tests/ops-kit/self-test.sh`). It also tests `hub/ci/check-names.py`, Alloy's error filter on real log
  lines, and the ERP's `/api/ext` addresses in nginx.

## The Rust job

The runner has no C compiler, and some crates (`ring`, `aws-lc-sys`) build C code. So the checks run in
the `rust:1` image with `docker run`.

- Not `docker build`: a build cannot keep a folder between runs that Docker's build cache trim leaves
  alone, and that trim deleted the whole cache after every job.
- The checkout goes in read-only and is copied inside the container, so the container (root) never writes
  into the runner's checkout. The copy is from the repository root, because a setup test reads the
  template's `agents.yaml`.
- The job's last step removes this job's container, and nothing else. A cancelled job can leave it
  running.

### Memory

The container has a hard limit of 6 GB, with no extra swap (`--memory` and `--memory-swap` are equal).
When a build needs more, Linux stops a program inside the container, and the job fails. Without the limit,
Linux stops the biggest program on the machine, and that can be a production program.

The build makes no debug info (`CARGO_PROFILE_DEV_DEBUG=0`, `CARGO_PROFILE_TEST_DEBUG=0`). Debug info makes
the linker use much more memory, and CI does not need it. Cargo builds with two jobs (`-j 2`), for the same
reason.

### The build cache

The job keeps one build cache in one named Docker volume, `hub-rust-ci-cache`, so a run does not build
every dependency from zero. Every branch and pull request shares it. It is the only thing the job leaves
on the runner. The job never touches any other image, container or volume.

- The volume holds the cargo registry and git files, and one target folder per `Cargo.lock`, Rust version
  and debug setting (the `-nodebug` end of the folder name). Builds with and without debug info never mix
  in one folder.
- `flock` on `/cache/.lock` makes a second run wait, so two runs never write the volume together.
- Before cargo runs, a volume over 20 GB is emptied. Cargo never deletes old build files, so old target
  folders stay until then.
- `CARGO_INCREMENTAL=0` keeps the incremental files out of the cache: they are large and CI does not reuse
  them.
