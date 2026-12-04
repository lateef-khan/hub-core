# Language skills: source

These 3 skills say how to write Python and Vue well. `conventions/python.md` and
`conventions/javascript.md` name them in their MUST READ lines. Those pages win when a skill says something
else.

The skills live in Hub Core's `template/hub/skills/`. The copier kit ships them to every company repo's
`hub/skills/`. A company never edits them. It gets new versions with `just hub-core-bump <version>`.

| Skill | Upstream | Commit | Use it for |
|---|---|---|---|
| `python-anti-patterns` | https://github.com/wshobson/agents, `plugins/python-development/skills/python-anti-patterns/` | `e66c24f24d475dff3d34cc3042038b4003ced44e` (2026-12-02) | A checklist of Python mistakes, read before you finish |
| `python-design-patterns` | the same repo, `plugins/python-development/skills/python-design-patterns/` | the same commit | KISS, one job per part, composition, the rule of three |
| `vue-best-practices` | https://github.com/vuejs-ai/skills, `skills/vue-best-practices/` | `198f0cd8f7f9c0a3d9b566ccc16de6677519ee78` (2026-10-23, v19.1.0) | Vue 3 with `<script setup>`. Skip its TypeScript parts: our pages are JavaScript |

- Copied on: 2026-12-04. Each folder matches the upstream commit byte for byte. Never edit them; a rule of
  ours goes in `conventions/`.
- License: MIT for both repos, in `LANGUAGE_SKILLS_LICENSE.md` (copies of the upstream `LICENSE` files).
- Left out: the other skills of both repos. `python-code-style`, `python-type-safety` and `python-resilience`
  clash with our `pyproject.toml` (line length, type checks) and with `hub_erp/shared/http.py`.

## Version lock

The pin is the commit in the table above and the committed folders. `skills-lock.json` does not list
these skills.

## How to update

In Hub Core:

1. Shallow-clone the upstream at the new commit into a temporary folder.
2. Copy each skill's folder over `template/hub/skills/<name>/`. In `wshobson/agents` the folders are under
   `plugins/python-development/skills/<name>/`. In `vuejs-ai/skills` they are under `skills/<name>/`.
3. Check `git diff`. Update the commit and the date in this file, and commit.
