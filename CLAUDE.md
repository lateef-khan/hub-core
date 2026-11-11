# Hub Core: rules for all code

- Inside a function, put one blank line between logical steps (Ruff never adds them). Applies to new
  and touched code in every language.
- Before you write or change any test, read `.claude/skills/tdd/SKILL.md` and follow it. The seams named in
  the task are the agreed seams. When the task names none, pick the seams yourself and list them, with why,
  in the PR; do not wait to confirm them. When the skill points to `codebase-design` or `code-review`, read
  the skill's own text for the idea and carry on.
- When a change adds or changes any test, run the `test-cleanup-audit` skill
  (`.claude/skills/test-cleanup-audit/`) on that change's diff at the end, before the PR.
- Repeated logic. If you find the same rule or action written in two or more places, do not refactor it
  in this task. Report it as a follow-up at the end. List each place, and name the one place where it
  should live.

## Rules for the ERPNext app (`erp-app/`)

- For every ERPNext change, use ERPNext or Frappe built-ins first (existing DocTypes, settings, reports,
  standard practice). Add custom code only when no built-in fits, and say which built-ins you checked and
  why each does not fit.
- This repo ships the Frappe/ERPNext skills in `.claude/skills/`. Use them for ERPNext work.
- A background job started once per record (from a document hook on save, insert or submit) uses a merged job
  (`shared/merged_jobs.py`, `docs/merged-jobs.md`), never a bare `frappe.enqueue`.
- A job started by a button or a settings save uses `frappe.enqueue` with a fixed `job_id` and `deduplicate=True`.

## Rules for UI work (pages, components, CSS, motion)

- For UI work only, read the matching `.claude/skills/<name>/SKILL.md` (`break-ui`, `mobile-native`,
  `pick-ui-library`, `review-animations`). The user can also start `pick-ui-library` and `review-animations`
  with their slash command.

## Rules for the Rust workspace (`rust/`)

- Use the `rust-skills` skill (`.claude/skills/rust-skills/`) for Rust work.
- Hub Core code, docs, tests and messages never name a company; company values come from settings.
- An SDK crate has resource groups (`client.contacts()`), serde wire models, one `Error` enum
  (`thiserror`) and no app logic.
  - An SDK's public API never takes or returns `serde_json::Value`.
  - A wire model is a `Deserialize`/`Serialize` struct that copies the JSON shape: `Option` for an
    optional field, unknown fields ignored.
  - Summaries, projections and decisions (what a call means, whether it is worth a note) live in the
    program that uses them, not in the SDK.
  - The one allowed `Value` is a named `#[serde(flatten)] extra` map. It keeps the fields we do not
    own when a program reads a record, changes it and writes it back.
- One public type per file, named after the type (`http_options.rs` holds `HttpOptions`). A module's
  `mod.rs` may hold only the type its folder is named after (`contacts/mod.rs` holds `Contacts`); every
  other public type gets its own file. No `types/` folder. One folder per module. Pure logic goes in the
  module's `utils/` with its tests next to it.
- Use a maintained library where one exists. Write own code only for GPT-Live, Chatwoot, GoTo and the
  Open WebUI REST API. If a library cannot do the job, say why in the task report, then use plain
  `reqwest`.
- Test expected values come from a spec, a real recorded answer, or the code being ported. Never from
  the code under test. No test asserts that something is absent.
- `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings` and `cargo test` pass. Build with
  `-j 2` on the server and in Docker (little free memory).
- Comments are few and say why, in plain words.
- Settings are read with `figment` from the environment. A feature's setting is
  `OPENWEBUI_<FEATURE>_<NAME>`, where the feature is the crate's name (`WEBCHAT`, `PHONE`, `KB`,
  `CALLS`, `DESK`, `SETUP`); what the whole program shares is `OPENWEBUI_HUB_<NAME>`; a documented
  shared name (`OPENAI_API_KEY`, `CHATWOOT_*`, `GOTO_*`) is also fine. A blank value counts as not set.
  A feature whose required setting is missing is turned off, and the log and `/health` name the
  variable; the other features still start.
- Secrets live only in `secrets/<env>.env`. Never log a token, a webhook URL that holds a secret, or
  GoTo's channel URL.
- Commits are conventional (`feat(rust): ...`).
