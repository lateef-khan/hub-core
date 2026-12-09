# A company app's rows


```python
# acme_custom/hooks.py
hub_erp_role_choices = ["acme_custom.access.role_choices.role_choices"]

# acme_custom/access/role_choices.py
from hub_erp.access.choices import FIELD_SERVICE
from hub_erp.access.types.role_choice import RoleChoice


def role_choices():
	return [RoleChoice(FIELD_SERVICE, ("Acme Field Service",))]
```

- Hub Core's rows come first, then each company app's, in install order. A row for a key that already has one replaces
  the whole row, so the last installed app's wins. A row does not add to Hub Core's roles: list them all.
- A row whose key Hub Core does not know, a row with no role, and a `warranty_approver` row with two roles stop with a
  `SetupError` that names the key, so a typo does not do nothing in silence.
- The rows are read once a request.
- Hub Core makes none of these roles. A row that names a role the site lacks is skipped where a record is made (the
  Workspace, a Workflow, the Notification), and matches nobody where a person is checked. A record none of whose roles
  the site has is not made: a later run makes it, once a role is there.
