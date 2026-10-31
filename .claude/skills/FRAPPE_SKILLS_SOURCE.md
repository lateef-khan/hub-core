# Frappe skills: source

These 53 skills come from the Frappe Claude Skill Package.

- Upstream: https://github.com/Impertio-Studio/Frappe_Claude_Skill_Package
- Commit: `36cfa807518f48e4210fac2a5afc6adafad4c53e` (2026-04-01, "bump to v3.2.0 (61 skills)")
- Copied on: 2026-10-16
- This copy came from the same upstream commit.
- License: LGPL-3.0, in `FRAPPE_SKILLS_LICENSE.md` (a copy of upstream `LICENSE.md`).
  Each `SKILL.md` says `license: MIT` in its front matter. That does not match upstream `LICENSE.md`.
  We keep the text as upstream wrote it. Treat the LGPL-3.0 file as the licence.

## What was copied

Only Markdown files from `skills/source/<group>/<skill>/`: each `SKILL.md` and its `references/*.md`.
The upstream groups (agents, core, errors, impl, ops, syntax, testing) are flattened. Claude Code
only finds `.claude/skills/<name>/SKILL.md`, one folder deep.

Changed from upstream (2 links, because of the flattening):

- `frappe-core-database/SKILL.md`: link to `frappe-syntax-query-builder` now `../frappe-syntax-query-builder/SKILL.md`.
- `frappe-core-database/references/query-patterns.md`: same link, now `../../frappe-syntax-query-builder/SKILL.md`.

## What was left out

| Item | Why |
|---|---|
| `skills/source/ops/frappe-ops-website-deploy/` (skill 61) | It needs `scripts/deploy.py`, a script that calls the Frappe REST API with an API key. We do not copy scripts. |
| `tools/`, `package.json`, `.github/`, `agents/openai.yaml` | Scripts, build tooling and Codex config. Not skill content. |
| `frappe-ops-deployment`, `frappe-ops-backup`, `frappe-ops-bench`, `frappe-ops-cloud`, `frappe-ops-upgrades`, `frappe-ops-app-lifecycle`, `frappe-agent-migrator` | Owner decision: server administration by hand (install, deploy, back up, upgrade, `bench` commands, Frappe Cloud). SpiritAI runs ERPNext in Docker with its own `just` recipes in `erpnext/`. `frappe-agent-migrator` is a version-upgrade runbook built on `bench switch-to-branch`, backup and restore. |
| `.gitkeep` files | Empty placeholders. |
| Root docs (`README.md`, `INDEX.md`, `CLAUDE.md`, `docs/`, ...) | Not skills. |

No hooks, `settings.json` changes, MCP servers, or `allowed-tools` fields exist in the copied skills.

## Text to know about

These are examples in the text. The skills do not run them on their own.
Claude Code still asks before it runs a command.

- `curl` examples with API keys and logins: `frappe-impl-whitelisted`, `frappe-impl-integrations`,
  `frappe-syntax-whitelisted`, `frappe-core-files`.
- `git add`, `git commit`, `git push` steps: `frappe-impl-customapp`.
- GitHub Actions workflow examples: `frappe-testing-cicd`.
- `sudo`, `bench`, `rm -rf` server steps: `frappe-ops-performance`, `frappe-ops-frontend-build`.
  The owner decided to keep both.
- Mentions of the removed skills in kept skills were deleted. Debugger rows that named `frappe-ops-bench` now show `-`.

## SpiritAI note

SpiritAI runs ERPNext in Docker. Apply server-file advice (MariaDB conf, Procfile, Gunicorn workers) through the repo's
compose and config files (see `erpnext/README.md`), not by editing a server by hand.
