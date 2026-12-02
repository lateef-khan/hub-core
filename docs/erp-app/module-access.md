# Module access

The ERP has no link from a role to the modules it shows. `access/module_access.py` adds one, from the company
app's `hub_erp_module_access`: each user sees the modules of their roles, plus the modules of `All`,
and every other module is blocked for them (`User.block_modules`, which the dock, sidebars,
workspaces, desktop icons and dashboards honor). System Manager sees everything. This is navigation
only: roles and DocType permissions are still the lock on the data.

A user sees the union of all their roles. A module that no role lists is blocked for everyone but
System Manager, and setup prints `Module access: no rule for ...`. Add it to the map to show it to a
role, or list it under `System Manager` to keep it for System Manager without the message.

When it applies:

- Every time a User is saved (`doc_events` User `validate`), so the rows save with the user. It runs
  after the framework's own `validate`, which has copied a Role Profile's roles into the user. Saving a Role
  Profile saves every user on it, so a role change through a profile reaches the modules too.
- Site setup and every `bench migrate` (`after_migrate`) apply it to every enabled user, and save only
  the users whose blocked modules differ. A change to the map reaches the users on the next update.
- Administrator and Guest are never touched.
- **A Module Profile loses.** The framework copies the profile's rows into the user in the same `validate`,
  then the map replaces them.

With no `hub_erp_module_access`, none of this runs: each user keeps the blocked modules they have, and a
Module Profile works as the framework made it.

A company's `hub_erp_module_access` names modules, so it names **Hub ERP** only, where it named "Hub ERP" and
"Service" before. A map that still lists "Service" blocks the module again for the roles whose list lacks it on the next `bench migrate`. Hub ERP has no menu of its own, so blocking it
hides no screen: each screen sits in an ERP sidebar (see [Where the screens are](screens.md#where-the-screens-are)).
