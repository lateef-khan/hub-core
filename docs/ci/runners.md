# The runners

Every job of `ci.yml`, `names.yml` and `release.yml` runs on one of two runner kinds:

- The self-hosted runner, labels `self-hosted` and `hubcore-lab`. It is a production server: the
  company's ERP and other programs run on the same machine. It costs no GitHub minutes, but a CI run
  takes CPU and memory from production.
- GitHub's own runner, `ubuntu-latest`. A new machine for each job, so nothing is kept between jobs.

## How a job picks its runner

Each workflow gives its first job this `runs-on`, and the other jobs reuse it with the YAML anchor
`*runner`:

```yaml
runs-on: &runner ${{ (github.event.repository.visibility == 'public' || vars.CI_RUNNER == 'github') && 'ubuntu-latest' || fromJSON('["self-hosted", "hubcore-lab"]') }}
```

- A job runs on GitHub's runner when the repository is public, or when the repository variable
  `CI_RUNNER` is `github`. Otherwise it runs on the self-hosted runner.
- The test reads `visibility == 'public'`, not `private == false`. An expression compares loosely: a
  missing value is `null`, and `null == false` is true. A missing `repository` in an event would then
  send the job to GitHub's runner. With `visibility`, a missing value falls back to the self-hosted
  runner.
- The workflows run on `push`, tag `push` and `pull_request`. Each of these events has
  `github.event.repository`. A new workflow with `schedule` or `workflow_dispatch` can reuse the same
  line: both events have it too.

## How to switch

- Prod is busy: set the variable. `gh variable set CI_RUNNER --body github --repo lateef-khan/hub-core`.
  The next job that starts runs on GitHub's runner. Switch back with
  `gh variable delete CI_RUNNER --repo lateef-khan/hub-core`. Any other value also means self-hosted. A
  person with write access can set it.
- The repository goes public: every job moves to GitHub's runner with no other change. Before that, read
  [Going public](#going-public). Only the owner can change the
  visibility (Settings > General > Danger Zone).

## What each runner costs

- Self-hosted: no GitHub minutes. It slows production while it runs.
- GitHub's runner, public repository: free, with no limit on minutes. The machine has 4 CPUs and 16 GB of
  memory.
- GitHub's runner, private repository: it uses the account's monthly allowance (about 2,000 minutes on
  GitHub Free, 3,000 on Pro, for a Linux runner). The machine has 2 CPUs and 8 GB. When the allowance is
  gone, jobs on GitHub's runner do not start until the next month or until the owner adds a budget.
- A full CI run on GitHub's runner takes longer than on the self-hosted runner, mostly the `rust` job: a
  GitHub machine has no build cache ([docs/ci/rust.md](rust.md)).

## What each step assumes

Every step works on both runner kinds.

- Each job first points `HOME` and `TMPDIR` into the job's own temp folder. On the self-hosted runner,
  the runner clears that folder at the start of the next job, so no tool keeps state between jobs.
  setup-python's interpreter is in the runner's shared tool cache, so a job installs packages into a venv
  in its temp folder. On a GitHub machine this does no harm.
- The tools the steps call without a setup action (`shellcheck`, `pipx`, `jq`, `curl`, Docker with
  `buildx`, Chrome) are on the self-hosted runner and on `ubuntu-latest`.
- The `rust` job and the release jobs remove only the containers and images they made. On a GitHub
  machine there is nothing else to remove.
- A newer run on the same branch or pull request cancels an older one. CI only tests and publishes
  nothing, so this is safe on `main` too. `release.yml` is not in this group.

## Jobs that reach production

None. No job deploys, and no job connects to a server. The release jobs push images to GHCR and delete
old image versions there; they do not touch a running server. A job added later that must reach
production stays on the self-hosted runner always (no runner expression), and runs only on `push` to
`main` or a tag, never on `pull_request`, and never when the repository is public.

## The visibility switch

A pull request from a fork runs the fork's own copy of the workflow files. The fork can change
`runs-on` to `[self-hosted, hubcore-lab]` and run its own code on the production server. The fork
settings are in Settings > Actions > General. Only the owner (admin access) can read or change them; a
login with write access gets 404 from the API.

### Going public

1. Before: run a secret scan over the whole history, every branch and tag
   (`gitleaks git --log-opts=--all`), and rotate each real secret. Going public shows the whole history.
2. Before: check that every image is private ([docs/ci/images.md](images.md)).
3. Make the repository public (Settings > General > Danger Zone).
4. Right after: set "Approval for running fork pull request workflows from contributors" to "Require
   approval for all external contributors". GitHub's default for a public repository is first-time
   contributors only, and the setting cannot be set while the repository is private (the API answers
   422). Check it with
   `gh api repos/lateef-khan/hub-core/actions/permissions/fork-pr-contributor-approval`: the answer must
   be `all_external_contributors`.
5. From then on, a maintainer never approves a fork run without reading every changed file first, the
   workflow files most of all.

### Going private

1. Make the repository private. Fork pull request workflows go back to off ("Run workflows from fork
   pull requests" under "Fork pull request workflows in private repositories").
2. Check that setting is off. Jobs move back to the self-hosted runner unless `CI_RUNNER` is `github`.

### What else changes

- Stars and watchers are erased at each switch, both ways. GitHub sets no limit on how often the
  visibility can change.
- Public to private: forks stay public and are cut off from this repository.
- Private to public: the Actions history and logs become visible to everyone.
- Anything that was public once (code, logs, a fork) can have been copied. Switching back does not undo
  that.
