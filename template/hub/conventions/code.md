# Rules for all code

- Inside a function, put one blank line between logical steps (Ruff never adds them). Applies to new and
  touched code in every language.
- Use a maintained library before you write your own code. In the ERP, the built-ins come first
  ([erpnext.md](erpnext.md)). Say in the PR which ones you checked and why each does not fit.

How code should read, and when to share it: [taste.md](taste.md).

## Shared channels

Use these. Do not build a second one.

| Job | Use |
| --- | --- |
| A page or Desk script asks the server | `hub_erp.data` (Hub Core's `docs/erp-app/frappe-ui-pages.md`, "Getting data"). The data call lint, `hub/ci/data_calls.mjs`, fails a direct call |
| A call to an outside HTTP service | `HttpSession`, `hub_erp.shared.http` ([outside-data.md](outside-data.md)) |
| A background job per record | a merged job, `hub_erp.shared.merged_jobs` ([erpnext.md](erpnext.md)) |
| A setup step makes or updates a record | `hub_erp.shared.ensure_document`, `hub_erp.shared.property_setter_once` |
| A function that `bench execute` runs | `@entry_point` (`hub_erp.shared.entry_point`) |
| Outside data comes in | a pydantic model ([outside-data.md](outside-data.md)) |

A company's own shared channels are in its `docs/conventions/index.md`.

## Share, do not copy

- Python code: a company app imports Hub Core's code (`from hub_erp.shared.ensure_document import
  ensure_document`). Never copy a Hub Core module into a company app.
- Tools and files a company repo runs (a lint, a check script, a compose file, these pages): Hub Core ships
  them through its copier kit, into the company repo's `hub/` folder, at the pinned Hub Core version
  (`_commit` in `.copier-answers.yml`). The company runs them from `hub/` and never edits them there. To
  change one, change it in Hub Core's `template/hub/`, cut a release, and take it with
  `just hub-core-bump <version>`.
- If you copy code or a file anyway, that copy is a Spotted line (below). Name the path it came from and
  the Hub Core version.
- Skills from outside (the `frappe-*` skills, `tdd`, the language skills): each repo installs them from
  their upstream with the `skills` CLI, pinned in `skills-lock.json`, at the same upstream commit in both
  repos. Never edit a skill's files. A rule of ours goes in these pages instead.

## Where new code goes

- Any company could use it: Hub Core. Python goes in `hub_erp.shared` or in the Hub Core feature that owns
  the job. A tool or file a company repo runs goes in the kit (`template/hub/`). Hub Core code, docs, tests
  and messages never name a company; company values come from settings or a company hook.
- Only one company needs it (its values, its outside systems, its business rules): that company's app.
- Not sure, or a company task needs a change in Hub Core: do your task without it, and raise a Spotted line
  that names the Hub Core change.

## Spotted a pattern problem? Raise it

What counts:

- A second hand-made client or helper for a job that a shared channel already does.
- A third way to do the same job (three ways to fill a provider list, three retry loops). Where no shared
  channel exists yet, two ways can wait; the third is the signal to make one.
- The same rule or action written in two or more places.
- Code that goes around a shared channel, or a copy of Hub Core code or files.
- Code that breaks a rule in these pages, or two rules that disagree.

What you do:

1. Finish your own task. Do not widen it. Do not refactor the pattern in this task.
2. Put a "Spotted" section in your PR body (or report), one line per finding:
   `Spotted: <what> at <path:line>, <path:line>. Suggest: <one-line fix, and the one place it should live>.`
3. Firstmate takes each line to the captain, who decides if and when to fix it. A yes becomes its own task.
   The decision becomes one rule line in the page that owns it.

## Fix in place, or raise

Fix what you find in place only when all three are true:

- the file is one your task already changes;
- the fix is small: a few lines, such as a comment with the wrong name or one that restates the code, an
  unused import, a stale doc path;
- nothing changes for anyone: no change to what a person sees, what is saved, or what is called. A message
  a person sees is not small: its translation changes too.

List each one under "Fixed in passing" in the PR body. Raise everything else.
