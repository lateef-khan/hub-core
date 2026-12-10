# Service: intake and order

The second part of the service side. A customer's report is the ERP's **Issue**; the order to put the unit right is
the ERP's **Warranty Claim** (Odoo's repair order). Both now know the unit and what its coverage says (see [Service:
warranty coverage](warranty-coverage.md#service-warranty-coverage)). No Frappe Helpdesk: Issue is the ERP's ticket, and the
Desk (Chatwoot) stays where the conversation is.

**Custom fields** (made by `service.apply.apply_service_fields` on every install and migrate, with the coverage fields above):

| Where | Field | Is |
| --- | --- | --- |
| Issue, after `issue_type` | `issue_types` (Table MultiSelect of **Case Issue Type**, labelled "Issue Type") | The types of the case. It takes the place of the ERP's single `issue_type`, which is hidden and stays empty (see [Issue types of a case](issue-types.md#several-types-on-a-case)) |
| Issue, after `issue_types` | `serial_no` (Link Serial No), `item_code` (Link Item, read-only: the unit's product), `conversation_url` (Data, URL) | The unit the customer reports on, and the link to the chat or call the case came from (see [Service: the case screen](case-screen.md#service-the-case-screen)) |
| Issue, after `resolution_details` | `resolution_type` (Link Resolution Type) | How a case solved with "Solved remotely" was solved (see [Service: the case path](case-path/next-steps.md#service-the-case-path-next-steps)) |
| Issue Type, after `description` | `parent_issue_type` (Link Issue Type), `is_group` (Check), and the hidden `lft`, `rgt`, `old_parent` | Make Issue Type a tree like Warehouse (see [Issue Type tree](issue-types.md#issue-type-tree)) |
| Warranty Claim, after `customer` | `issue` (Link Issue), `sales_order` (Link Sales Order) | The report this claim serves, and the order that bills it (a saved Sales Order made from the claim fills it; see [Service: parts and billing](parts-and-billing.md#service-parts-and-billing)). Neither is needed: a claim can start without an Issue |
| Warranty Claim, after those, section "Coverage Override" (permlevel 1) | `coverage_override` (Check), `override_reason` (Small Text, needed when ticked), `override_by` (Link User, read-only), `override_on` (Datetime, read-only) | The approver's override of the coverage (see [Service: the warranty gate](warranty-gate.md#service-the-warranty-gate)) |
| Warranty Claim, after those | `parts` (Table of [**Warranty Claim Part**](warranty-claim-part.md), labelled "Items") | The items to add to the unit or take out of it. A company that calls them "parts" changes the label with a Translation (Customize Form, Change Label) |

A case can have several issue types: see [Issue types of a case](issue-types.md).

**What happens**

- **Coverage on the forms.** An Issue or a Warranty Claim with a `serial_no` shows the coverage view at the top (see [Warranty
  components](warranty-coverage.md)), from `coverage.resolve`; the claim folds the list under "See parts". The claim asks for the day of its Issue Date;
  the Issue, for today. It is a whitelisted call, `hub_erp.service.claims.coverage_of(serial_no, on_date)` (`view`, and the sentence
  as `line`), open to a user who may read Issues or Warranty Claims (Support Team and Maintenance User have no right on Serial No in
  the ERP).
- **Covered lines.** A claim keeps no check for parts or labor: each part line starts Covered as the unit's coverage on the
  Issue Date covers its Item (`warranty_gate.covered_items`: the component that lists the Item, else Support Settings'
  **Component for Unlisted Parts**), and a person may untick it. Ticking a line the coverage does not cover needs the override
  (see [The warranty gate](warranty-gate.md)).
- **Warranty Claim button.** Create > **Warranty Claim** on a saved Issue that is not Closed (`claims.make_warranty_claim`, like
  the ERP's "Task" button). It opens a claim with the Issue's customer, unit, company, text (`description`, else `subject`) and sender,
  and keeps the `issue` link. The claim is not saved until the person
  saves it. The Issue's **Connections** list the claims made from it.
- **SLA.** The first install of the service side turns on the ERP's **Track Service Level Agreement** in Support Settings,
  together with the Warranty Starts On default (while nobody has saved that one). A site that already had the service side gets the
  switch once on its next migrate, from the patch `hub_erp.service.patches.turn_on_sla_tracking` (`patches.txt`). After that the
  switch stays as the user leaves it. A Service Level Agreement is data a company makes: the ERP lets one apply to Issue and to Warranty Claim.
- **An AI agent** opens the claim as a draft: it starts in the review Workflow state **Proposed**, and a person
  moves it on (see [Review Workflows](../review-workflows.md#the-workflows)). A claim a person makes starts Open. Its parts rows go with it.
- A Warranty Claim is not submittable in the ERP, and still is not. Its `status` is the ERP's own.
