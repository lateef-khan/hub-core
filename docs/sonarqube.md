# The SonarQube new-code check

`scripts/sonar-new-code.py` fails when a branch adds a SonarQube problem on a line it changed.
`scripts/pipeline-lint.sh` runs it last. Run it by hand from the repository root:

```sh
scripts/sonar-new-code.py [--base origin/main]
```

It prints each problem as `file:line rule message`. Exit 1 means the branch added a problem.

## What it scans

- It scans the whole repository, less a fixed list of paths that are not Hub Core's code (`NOT_OUR_CODE`
  in the script). A new folder of code is scanned with no change to the script.
- The skip list: `.claude/skills/` (installed agent skills), `docs/` and every `*.md`, `node_modules/`, Rust
  `target/`, `.sqlx/` query files, `dist/` and `build/` output, `__pycache__/`, `.venv/`, vendored script
  folders (`public/js/lib/`, the DuckDB extensions in `duckdb-ext/`), the templated scripts in `www/*.js`,
  `*.min.js`, `*.min.css`, `*.map`, `*.jinja` templates, lock files (`package-lock.json`, `Cargo.lock`,
  `uv.lock`, `skills-lock.json`), test fixtures and audio (`tests/fixtures/`, `tests/audio/`), and images,
  fonts and other binary files.
- Test files are scanned as tests: `__tests__/`, `*.test.*`, `*.spec.*`, `test_*.py` and
  `rust/crates/*/tests/`.
- When a path holds files that are not our code, add its pattern to `NOT_OUR_CODE`. The same list drops
  changed files before the scan and tells the scanner what to skip.

## What "changed" means

SonarQube Community Build cannot compare a branch with main, so "changed" comes from git. It is the lines
in the added or changed hunks of `git diff --unified=0 <merge base of the base and HEAD>`, plus every line
of a new untracked file. Uncommitted edits count, so a fix round sees its own fix. The diff uses fixed
`a/` and `b/` prefixes, so a user's `diff.noprefix` or `diff.mnemonicPrefix` setting cannot change the
paths.

Only the changed files are copied into a temporary folder and scanned. A problem on a line the branch did
not change does not fail the check, so old code in a folder that is now scanned does not block a PR.

## The check project

The check scans into its own project, `hub-core-check`, so the main `hub-core` dashboard keeps the full
scan. That project must exist and use the "Hub Core" Python and HTML quality profiles, the same as
`hub-core`. When it does not exist, or uses other profiles (the default "Sonar way"), the check skips
before the scan. So the scanner never makes the project, and the rules Hub Core turned off never block a
branch.

One-time set-up, with the admin user token (do the second call for `language=web` too):

```sh
curl -u "$TOKEN:" -X POST localhost:9000/api/projects/create -d project=hub-core-check -d name=...
curl -u "$TOKEN:" -X POST localhost:9000/api/qualityprofiles/add_project \
    -d project=hub-core-check -d language=py -d 'qualityProfile=Hub Core'
```

## When it skips

The check only works on the laptop that runs SonarQube. It skips with a warning, and exits 0, when it
cannot do its job: no SonarQube answer, no token, no Docker, no set-up check project, a failed scan, or a
GitHub Actions runner. A skip never blocks the work.

## The token

The token comes from `SONAR_TOKEN`. When it is not set, or the server rejects it, and `~/.local/bin/kp-run`
exists, the script runs itself again under kp-run with the vault entry "Secret/SonarQube token". The token
is never printed. kp-run exits 1 or 2 before it starts the script when the vault or keyring is not
available, which looks the same as "found problems". So the child touches a file to show it started, and
the check skips when that file is missing.

## Scanner settings

- The scanner runs in the `sonarsource/sonar-scanner-cli` image. Its work folder is set to
  `/usr/src/.scannerwork`, because the image keeps it outside the mount unless told.
- The clippy report is off (`sonar.rust.clippy.enabled=false`), because the lint step runs cargo clippy
  itself.
- One scan runs at a time. A lock in `~/.cache/sonar-new-code/` makes other checks wait, for up to 30
  minutes.
