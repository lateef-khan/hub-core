# Language skills: source

These 3 skills say how to write Python and Vue well. `template/hub/conventions/python.md` and
`template/hub/conventions/javascript.md` name them in their MUST READ lines. Those pages win when a skill
says something else.

| Skill | Upstream | Commit | Use it for |
|---|---|---|---|
| `python-anti-patterns` | https://github.com/wshobson/agents, `plugins/python-development/skills/python-anti-patterns/` | `e66c24f24d475dff3d34cc3042038b4003ced44e` (2026-12-02) | A checklist of Python mistakes, read before you finish |
| `python-design-patterns` | the same repo, `plugins/python-development/skills/python-design-patterns/` | the same commit | KISS, one job per part, composition, the rule of three |
| `vue-best-practices` | https://github.com/vuejs-ai/skills, `skills/vue-best-practices/` | `198f0cd8f7f9c0a3d9b566ccc16de6677519ee78` (2026-10-23, v19.1.0) | Vue 3 with `<script setup>`. Skip its TypeScript parts: our pages are JavaScript |

- Copied on: 2026-12-04, with the `skills` CLI (`--copy`), so each folder matches the upstream commit byte for
  byte. Never edit them; a rule of ours goes in `template/hub/conventions/`.
- License: MIT for both repos, in `LANGUAGE_SKILLS_LICENSE.md` (copies of the upstream `LICENSE` files).
- Left out: the other skills of both repos. `python-code-style`, `python-type-safety` and `python-resilience`
  clash with our `pyproject.toml` (line length, type checks) and with `hub_erp/shared/http.py`.
- A company repo installs the same 3 skills with the same commands, at the same commits. The MUST READ
  lines name `.claude/skills/<name>/SKILL.md`, the same path in every repo.

## Version lock

`skills-lock.json` (repo root) records each skill's upstream, path, commit and a content hash. The
committed `.claude/skills/<name>/` folders are the pinned version.

## How to update

Run these from the repo root. If git refuses the clone because `core.hooksPath` is set in the environment,
run them with that setting unset (`env -u GIT_CONFIG_COUNT -u GIT_CONFIG_KEY_0 -u GIT_CONFIG_VALUE_0 ...`).

```
npx skills@latest add wshobson/agents -s python-anti-patterns -s python-design-patterns -a claude-code --copy -y
npx skills@latest add vuejs-ai/skills -s vue-best-practices -a claude-code --copy -y
```

Then check `git diff`. The CLI may blank the `computedHash` of skills it did not install; put those back.
Update the commits and the date in this file, and commit.
