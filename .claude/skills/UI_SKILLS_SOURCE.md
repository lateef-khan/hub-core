# UI skills: source

These 4 skills come from Emil Kowalski's skills repo. That repo has 16 skills. We copy only 4.

- Upstream: https://github.com/emilkowalski/skills
- Commit: `f1090bec277140d02ed202440185ad9d02ac1490` (2026-11-02, "Update Motion hardware acceleration guidance for m...")
- Copied on: 2026-11-03
- License: MIT, in `UI_SKILLS_LICENSE.md` (a copy of upstream `LICENSE`).

## What was copied

| Skill | Use it for |
|---|---|
| `break-ui` | Try to break UI with worst-case data |
| `mobile-native` | Make a web page feel native on a phone |
| `pick-ui-library` | Pick a trusted library instead of writing one by hand |
| `review-animations` | Strict review of animation and motion code |

Each `.claude/skills/<name>/` folder is a copy of upstream `skills/<name>/`, not a symlink.
Each file matches the upstream commit byte for byte. This includes the reference files
`break-ui/CATALOG.md` and `review-animations/STANDARDS.md`.

The other 12 upstream skills are left out. They are not used in this repo.

## Version lock

The committed `.claude/skills/<name>/` folders are the pinned version. They match the upstream commit recorded above.

`skills-lock.json` (repo root) records the upstream source and a content hash of each skill.
Use it to see that a skill changed. It does not hold a commit, so it cannot bring old files back.
The update command writes it.

## How to update

Run this from the repo root. It fetches the latest upstream copy of the 4 skills and rewrites `skills-lock.json`:

```
npx skills@latest add emilkowalski/skills -s break-ui mobile-native pick-ui-library review-animations -a claude-code --copy -y
```

Then check `git diff`, update the commit and date in this file, and commit.

## Restore

To restore the pinned version, restore the committed files from git:

```
git checkout -- .claude/skills/break-ui .claude/skills/mobile-native .claude/skills/pick-ui-library .claude/skills/review-animations skills-lock.json
```
