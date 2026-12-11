# Writing the docs

- Start at [index.md](index.md). Every folder has an `index.md`. It says what the area is, then gives each
  child a line or two and a link. Open only the pages the task needs.
- One home per fact. Other docs link to that home; they do not repeat it.
- A new doc gets its line in its parent `index.md` in the same change. Code, comments and other docs name a
  doc by its path from the repository root (`docs/erp-app/search/index.md`).
- When a doc is too long, turn it into a topic folder: `shop.md` becomes `shop/index.md`, which says what
  the topic is and links to smaller child files, one sub-topic each. Fix every link to the old file.

## The checks

A Claude Code hook runs both right after Claude edits a doc, a `README.md` or a `CLAUDE.md`
(`.claude/settings.json`, `.claude/hooks/docs-check.py`). It shows the problems to Claude; fix them at once.
A person can run `scripts/docs-check.py` by hand.

- **Length and orphans** (`scripts/docs-check.py`).
  - The checks read two doc trees: `docs/` and the shared conventions, `template/hub/conventions/`. Each
    has its own root `index.md`.
  - Length: a doc in a doc tree that the branch adds or changes holds at most 1,000 words. A word is
    anything between spaces, so a link or a code name is one word. A doc the branch does not touch is not
    measured. A move that keeps the word count is not a change.
  - When the length check fails, do these in order. First, move each part to the child doc that owns it
    (make the topic folder if there is none) and leave a one-line link in its place. Then shorten what is
    left. Raise the limit (`WORD_LIMIT` in `.claude/hooks/docs-check.py`) only with a reason in the PR.
  - Orphans: every doc in a doc tree has a link from its parent `index.md`. The parent of `a/index.md` is
    the `index.md` one folder up. When it fails, add the doc's line to that `index.md`.
- **Links** (`lychee`, offline). Every local link and `#anchor` in `docs/`, `template/hub/conventions/`,
  `GLOSSARY.md` and every `README.md` and `CLAUDE.md` must point at a file and a heading that exist. Web
  links are not checked. When it fails, fix the link. lychee 0.24.2 must be installed on each computer, on the PATH
  (`cargo install lychee --version 0.24.2 --locked`, or the binary from
  <https://github.com/lycheeverse/lychee/releases>). Without it the hook says the link check could not run.
