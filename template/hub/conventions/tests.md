# Tests

- Before you write or change any test, read `.claude/skills/tdd/SKILL.md` and follow it. The seams the task names are the agreed seams.
  When the task names none, choose them yourself and list the seams and why you chose them in the PR. Do not stop to ask.
  When the skill points to `codebase-design` or `code-review`, read the skill's own text for the idea and carry on.
- When a change adds or changes any test, run the `test-cleanup-audit` skill (`.claude/skills/test-cleanup-audit/`)
  on the change's diff at the end, before the PR.
- A test's expected value comes from a spec, a real recorded answer, or the code being ported. It never
  comes from the code under test. No test asserts that something is absent.
