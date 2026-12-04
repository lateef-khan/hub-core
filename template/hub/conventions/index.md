# Shared conventions

How code is written in Hub Core and in every company repo built on it. Hub Core owns these pages. In a
company repo they are in `hub/conventions/`, written by copier at the pinned Hub Core version: never edit
them there (`hub/ci/check-drift.sh` fails). A shared rule changes in Hub Core's `template/hub/conventions/`.

The root `CLAUDE.md` must import this page (`@hub/conventions/index.md` in a company repo), so it loads in
every session. Each repo's own rules are in its
`docs/conventions/index.md`, which the root `CLAUDE.md` also imports. Before you do one of these, read its page.

- Every change: [code.md](code.md) (rules for all code, the shared channels, share do not copy, and what to
  do when you spot a pattern problem).
- Every comment, docstring, doc, message a person sees, commit message or PR text: [naming.md](naming.md)
  and [comments.md](comments.md).
- Python: [python.md](python.md).
- JavaScript or Vue: [javascript.md](javascript.md).
- When you design a client, helper or module, or read your own diff before the PR, read
  [taste.md](taste.md).
- Any test: [tests.md](tests.md).
- An ERP change: [erpnext.md](erpnext.md).
- UI work (pages, components, CSS, motion): [ui.md](ui.md).
- Code that reads outside data (an API body or JSON argument, an outside service's answer, a company hook's
  dict): [outside-data.md](outside-data.md).

## Shared or one company's

- A rule that holds for any company's code goes here, in Hub Core. A rule that only one company needs goes
  in that company's `docs/conventions/`. A company page never repeats a shared rule. It adds to the rule,
  or it names the one place where it differs, and why.
- Code follows the same test. See "Where new code goes" in [code.md](code.md).
