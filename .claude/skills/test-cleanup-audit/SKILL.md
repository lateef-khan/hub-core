---
name: test-cleanup-audit
description: Audit test files changed in a git diff (a branch, a PR, staged changes) for bloat — duplicate tests that check the same behavior twice under different names, and tests that assert code/lines/behavior merely exist rather than checking against a real spec or known value. Removes the redundant ones and runs the affected test suite as proof nothing broke. Use this whenever the user asks to "clean up tests", "audit tests", "review test bloat", "dedupe tests", or asks for a second pass over test files after a feature branch or PR is done. Do NOT use this for writing new tests, for general code review, or for test files that are not part of the current diff.
---

# Test Cleanup Audit

Find and remove duplicate or pointless tests in a git diff, then prove the suite still passes.

## Why this matters

Agents (and people in a hurry) tend to write one test per line of code instead of one test per behavior.
That produces two problems this skill exists to catch:

1. **Duplicate coverage** — two tests that exercise the same code path and assert the same outcome,
   just with different variable names or slightly different wording in the test name. They don't add
   confidence, they add noise and maintenance cost.
2. **Tests with no independent source of truth** — a test whose expected value is just a copy of what
   the code does, or a test that asserts a symbol/line/call no longer exists. These don't catch real
   bugs; they just restate the implementation. See "What counts as a real defect" below.

## Scope — stay inside the diff

This is an audit of **changed test files only**, never a sweep of the whole repo.

1. Find the diff base. Default to the merge-base with the main branch (`git merge-base main HEAD` or
   ask the user which branch/commit to diff against if it's ambiguous). If the user names a PR number,
   commit, or branch, use that instead.
2. List only the test files touched in that diff:
   ```
   git diff --name-only <base>...HEAD -- '*Tests.cs' '*test*' '*spec*'
   ```
   Adjust the path filter for the project's test-file naming convention (e.g. `*.test.ts`, `test_*.py`,
   `*_test.go`).
3. For each changed test file, read the **diff hunks**, not the whole file, unless the file is small or
   entirely new. Large pre-existing test files usually have hundreds of unrelated, already-good tests —
   reading the whole file wastes context and risks flagging things you were never asked to touch.
4. Never edit or flag a test file that isn't in that diff. If you notice unrelated bloat while you're in
   there, mention it to the user afterward — don't fix it without being asked.

## What to flag

Only these two things are worth deleting. Everything else, leave alone — a long or verbose test is not
by itself a problem.

**Duplicate tests.** Two (or more) tests are duplicates when they:
- call the same method/route/component with equivalent inputs, and
- assert the same outcome, and
- differ only in naming, comment wording, or trivially different literal values that don't exercise a
  different code path (e.g. `"first turn"` vs `"first"` as a message body when neither string is
  actually being asserted on).

They are **not** duplicates if the different inputs actually route through different logic — e.g. one
test checks "no catalog entry for this model" and another checks "no catalog at all"; those are two
different states even though the assertion (`Assert.Null`) looks the same. When in doubt, trace what
code path each test actually exercises before deciding it's a duplicate.

**Tests with no independent source of truth.** A test's expected value must come from outside the
code under test — a spec, a written-down example, a known-good literal, an external API contract.
Flag (and remove) a test if:
- it asserts that a symbol, file, flag, export, or call no longer exists (assert-that-it's-gone tests
  break for the wrong reasons and prove nothing about behavior — see the project's own testing rule if
  one is set in CLAUDE.md)
- its "expected" value was computed by copying the implementation's own logic rather than an
  independent example

## What to do when you find a duplicate

Keep exactly one test — the one with the clearer name, or the one that pairs naturally with a sibling
test (e.g. keep `TwoConversations_CarryDifferentSessionIds`'s counterpart
`TwoRequests_CarryTheSameSessionId` over a same-behavior test named something unrelated, because the
two read together as a matched pair). Delete the rest. Don't rewrite the survivor unless it's actually
wrong — the goal is removing noise, not restyling working tests.

## Proof, not narration

After removing tests, run the affected test project or a filter scoped to the changed test classes.
A green run is the proof the cleanup was safe — don't just assert in prose that "this should still
work." If a run fails, that's a signal you deleted something that wasn't actually a duplicate; restore
it and look again rather than patching the test to force it green.

Example (.NET / xUnit):
```
dotnet test <project> --filter "FullyQualifiedName~<ChangedTestClassName>"
```
Adjust the runner and filter syntax to the project's actual stack (`npm test -- -t <name>`,
`pytest -k <name>`, `go test -run <name>`, etc.) — check the repo for its usual test command before
guessing.

## Reporting back

Keep the report short:
- which files you looked at (scoped to the diff)
- what you removed and why it was a true duplicate (name both tests, one line each)
- what you left alone and why, if anything looked borderline
- the test run result (pass count, not just "it passed")

Don't produce a written analysis document — this is a quick pass with a small diff as the output, plus
a terminal test run as proof.
