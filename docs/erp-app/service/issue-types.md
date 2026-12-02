# Issue types of a case

A case is the ERP's Issue. A case can have several issue types: a refund that is also a setup problem. The types are Hub Core's
[Issue Type tree](#issue-type-tree). The code is `service/case_issue_types.py`.

## Several types on a case

The ERP's `issue_type` is one Link, and the ERP cannot change the type of one of its own fields. So Hub Core hides it and puts a
Table MultiSelect in its place, with the same label, "Issue Type":

- The field `issue_types` (a Custom Field, `service/custom_fields.py`) holds rows of the child DocType **Case Issue Type**, which
  has one Link to Issue Type. It sits where `issue_type` sat, and Hub Core's other Issue fields follow it.
- `issue_type` is hidden by two Property Setters (`apply_case_issue_types`, on every install and migrate): `hidden` is on, and
  `in_standard_filter` is off, so the old field has no box in the Issue list.
- Nothing writes `issue_type`. The `validate` hook of Issue (`check_case_issue_types`) empties it. A caller that still writes
  it (an API client, a script) has the value added to `issue_types`, so the old name loses no data.
- Only a type with no types under it can be picked: the box lists such types only, and the hook refuses a group the case did
  not have before. A case that already names a group (from before this change) keeps saving until someone picks a leaf.
- A case with no type is allowed, as before.

**Where it shows**

- **The Issue list.** A standard filter "Issue Type" (`public/js/issue_list.js`) filters on the rows of the case, so a case with
  two types shows when either is picked. It filters on one type; a group name matches no case, because a case names leaves.
- **Reports.** The ERP's Issue Summary and Issue Analytics read `issue_type`, so they show nothing for a case now. Hub Core has
  its own two, in the Quality reports of the sidebar. The ERP's own are not changed.
  - **Issue Summary by Issue Type**: for each type, the cases opened between two dates, in total and in each status.
  - **Issue Analytics by Issue Type**: for each type, the cases opened in each week, month, quarter or year.

  **A case counts once under each type it has**, so the rows add up to more than the number of cases when a case has two types.
  Cases with no type are in the row "Not set". Both reports can be limited to one Customer or Priority.
- **A Service Level Agreement** condition reads the case as the ERP does: write `"Refund" in [row.issue_type for row in doc.issue_types]`
  where it said `doc.issue_type == "Refund"`. A Service Level Agreement, a saved report or a saved list filter that names
  `issue_type` is the company's own data: edit it by hand (see [Upgrading the ERP app](../upgrading.md#several-issue-types-on-a-case)).

## Issue Type tree

The ERP's Issue Type is a flat list. Hub Core makes it a tree, as Warehouse is one, so the types of cases can sit in groups (Billing > Refund). A case picks its types from it (see [Several types on a case](#several-types-on-a-case)). A site that installs Hub Core gets it (`service/issue_type_tree.py`):

- The tree fields in the table of custom fields in [Service: intake and order](intake-and-order.md#service-intake-and-order), made with the other custom fields.
- `is_tree`, a DocType-level Property Setter (`apply_issue_type_tree`, on every install and migrate). A Custom Field cannot switch a DocType's flags.
- The controller `IssueTypeTree`, set in `override_doctype_class` in `hooks.py`: the ERP's own Issue Type controller plus the framework's `NestedSet`.
- The Tree view's Add dialog, which asks for a new type's name (`public/js/issue_type_tree.js`, `doctype_tree_js` in `hooks.py`): an Issue Type is named by hand, so the framework's dialog has no name field of its own.
- One root group, "All Issue Types" (`seed_issue_type_root`, in `seed_service`), so a new type has a place. It is made once; staff rename or delete it as they like.

Open **Issue Type** in the list and choose **Tree** to see it, then add a type under a group. A type with no parent still works: it shows at the top of the tree. A case cannot newly pick a group, only a type with no types under it.

On a site that already has Issue Types, they have no parent and no `lft`/`rgt` until someone places them. That is a one-time job for that site and is not code of this app: set `parent_issue_type` of each type to the root, then call the framework's `rebuild_tree("Issue Type")`.
