# Role choices

Which ERP role works the Service Desk, reviews the AI agent's drafts or opens Field Service is the company's choice, not
Hub Core's. Hub Core still needs a role name for each of these, so it keeps them in one table, `hub_erp/access/choices.py`.
Each row is a `RoleChoice` (`hub_erp/access/types/role_choice.py`): a key, and the roles that screen or action uses. The
company app replaces a row through one hook, `hub_erp_role_choices`.

Each default is the role name Hub Core's code used before the table, so a site with no company row works as before.

- [The role choices table](table.md): each key, its default roles, what uses it, and when a row change reaches a site.
- [A company app's rows](company-rows.md): how a company app replaces a row through `hub_erp_role_choices`, and the rules for its rows.
- [Read at once, or made once](made-once.md): which rows follow a change at the next request, and which feed a record made once.
- [Not in the table](not-in-table.md): the roles that are not choices, and where a company changes each.
