# Python

MUST READ BEFORE PYTHON IMPLEMENTATION:
[../skills/python-anti-patterns/SKILL.md](../skills/python-anti-patterns/SKILL.md) and
[../skills/python-design-patterns/SKILL.md](../skills/python-design-patterns/SKILL.md). For the framework's API, use the `frappe-*` skills
([erpnext.md](erpnext.md)). When a skill and this page disagree, this page wins: for example, our
`pyproject.toml` sets the line length and the checks, not the skill.

For the ERP apps (`hub_erp`, a company's app) and the repo's scripts. A rule a tool checks is not repeated here.

## The tools set the format

- `ruff format` and `ruff check`, with the app's `pyproject.toml`: tabs, 110 columns, as in the framework's
  own apps. Do not hand-format against them.

## Names and layout

- Name things as PEP 8 does: `snake_case` modules, functions and variables, `PascalCase` classes,
  `UPPER_CASE` constants. Ruff does not check names here, so you do. A file name with a hyphen cannot be
  imported.
- Make one folder per feature, named for what it does for the business, not for its kind of code. The
  feature's types go in its `types/`, one type per file, named for the type. Its tests go in its
  `__tests__/`, in files named `test_<thing>.py`.
- The framework finds `hooks.py`, `modules.txt`, `patches.txt`, `fixtures/` and `translations/` by their
  place, so they stay at the package root.
- Code that talks to the framework imports `frappe` at the top. Put pure checks in their own functions, so
  a test needs no site.

## Type hints

- A new or changed function gets hints on its parameters and its return value. Why: the reader sees the
  shape without opening the callers. Do not add hints to code your task does not change.

## The framework's own rules

- Wrap every message a person sees in `_()`, in Python and in Jinja. Why: text that is not wrapped is not
  translated.
- Never build SQL with an f-string, `%` or `.format`. Pass the values as parameters. Use the ORM
  (`frappe.get_all`, `frappe.get_doc`) before `frappe.db.sql`. A whitelisted method that runs raw SQL must
  check the person's rights itself, because raw SQL skips them.
- Business rules run on the server, in Python. A form script only shows, asks and calls.
- Extend the framework and the ERP through hooks (`hooks.py`, `doc_events`, `extend_doctype_class`). Never
  change their code.
- `frappe.db.set_value`, `db_set` and raw SQL writes skip the document's hooks. They also skip the realtime
  message that clears a page's cached answers. Use them only when you mean to skip those, and say why in a
  comment.

## Docstrings

- A module starts with a docstring of one to three sentences. It says what the file is for, and the
  outside facts a reader needs (Hub Core's `external_api/ms365_mail/client.py`).
- A function gets a docstring only when its name, its hints and its code do not say it all. Write one line
  as a command ("Return the open cases of a customer."). Add more lines only for the why. Do not list
  `Args:` or `Returns:`; the hints say that.
