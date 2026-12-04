# Names: the ERP and the framework

The ERP is ERPNext, and the framework under it is Frappe. Say "the ERP" and "the framework" in every
comment, docstring, doc, message a person sees, commit message, PR title and PR body. In a list of apps,
name them the same way: "the framework, the ERP, CRM and Webshop".

Keep the real name only where the text must match something outside, letter for letter:

- Code: a package, module, import, class, function, API path, setting key, header, file or folder name
  (`import frappe`, `frappe.get_doc`, `apps/frappe/`, `X-Frappe-CSRF-Token`, the `frappe-*` skills).
- Text a screen shows, quoted as it shows: "Frappe Support", "Sent via ERPNext", "Built on Frappe".
- Another product whose own name holds the word: `frappe-ui`, `frappe_docker`, Frappe Helpdesk, Frappe
  Cloud.
- A version: "ERPNext v16.50", "Frappe 16.54". The two have their own version numbers, so the name says
  which one.
- This page, which must name them once.

Put a kept name in backticks or quotes, so the reader sees it is a name.

## Names in code

- Names say what a thing is for in the business, in the glossary's words.

## The check

A script checks this rule, so nobody has to find the names by eye: `hub/ci/check-names.py` (in Hub Core,
`template/hub/ci/check-names.py`). It reads only the lines your branch adds and your commit messages, so
old text fails only when you edit its line. Hub Core runs it in the pipeline lint
(`scripts/pipeline-lint.sh`) and in CI, where it also reads the PR title and body.

- A name passes in a code span, a fenced code block or a web link, before a version, in a product or
  screen name above, or as part of code or a path.
- In docs, plain text and commit messages, double quotes keep a name too. In code they do not, because a
  message a person sees is a quoted string.
- A line that must keep a name the check does not see as kept gets a `names-ok: <reason>` comment.

Run it before you open the PR, on the branch and on the PR text:

```sh
hub/ci/check-names.py
printf '%s\n\n%s\n' "$TITLE" "$BODY" | hub/ci/check-names.py --text -
```
