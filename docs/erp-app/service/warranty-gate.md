# Service: the warranty gate

A part is free under the warranty only when the unit's coverage covers it, or when an approver says so with a reason; the visit time
is free by default only when the coverage covers it (`service/warranty_gate.py`). It is the common pattern of service systems: the coverage decides, a "not covered" line is charged,
and a manager's goodwill is a separate, recorded decision. The case itself is never blocked: a line that is not covered is a paid line.

- **The claim** (`check_claim`, a `validate` hook of Warranty Claim). An `Add` line ticked **Covered** must be covered by the unit's
  coverage on the claim's Issue Date: by its Item's Warranty Component (see [The parts of a
  component](warranty-coverage.md): the component that lists the Item, else Support Settings' **Component for Unlisted Parts**; with neither the line is not covered), or by a whole-unit coverage. Else the
  save is refused with the reason, for example "Row 1: P-MOTOR is Covered. Motor coverage of SN-123 ended on 01-03-2026. Ask a
  Maintenance Manager to override." A claim with no Serial No covers nothing. A line is checked when it is new or its Item, Action or
  Covered changes, and every line when the claim's unit, Issue Date or override changes; a save that changes none of them (a delivery that
  closes the claim) is not stopped by coverage that ended later. Unticking is always allowed.
- **The override.** Support Settings, section "Warranty and Service", has **Warranty Approver Role** (`warranty_approver_role`,
  Link Role; empty: the `warranty_approver` row of the [role choices](../access.md#role-choices), default Maintenance Manager, ERPNext's own role for Warranty Claims and visits, which has no right on manufacturing). That
  role ticks **Coverage Override** on the claim, gives the **Override Reason**, ticks the lines to give free and saves. The override
  covers the lines that are Covered when the approver saves: the server ticks their **Override Covered** (Warranty Claim Part,
  read-only, set only by the server). It does not make the visit time free (see "The visit time" below). A line another person
  adds or ticks Covered later, or whose Item changes or Qty goes up, is checked against the coverage as above (a lower Qty keeps
  the override). When another person changes the claim's unit or Issue
  Date, no Override Covered holds: every Covered line is checked against the new coverage. The
  approver covers them by saving the claim again. The server writes **Override By** and **Override
  On**, and a Comment on the claim and on its Issue: "Covered by override: <reason> - <user>". Unticking the override clears the four
  fields and every Override Covered, and every Covered line is checked again. The fields are at permlevel 1:
  the approver role reads and writes them, and the `override_readers` roles (default Maintenance User) read them
  (`access/override_rights.py`). Each right is given once per role by site setup or a migrate, and a new approver role gets its rights
  when Support Settings is saved; a right a company takes away in Role Permissions Manager stays away. The gate also asks for the role
  in the setting, so a role that was approver before can no longer change the override. Track Changes keeps every change.
- **The order** (`check_order`, a `validate` hook of Sales Order). A line **Given Under Warranty** must come from a claim line that is
  Covered and allowed (by the coverage on the claim's Issue Date, or Override Covered on a claim with the override), or be an RMA
  replacement whose old unit is covered on the order's date: Support Settings' **Component for Free Replacement** covers it, or, when that is blank, any component does. The RMA's **Make Replacement Order** writes the RMA line on each
  order line (Sales Order Item `rma_item`, hidden) and makes a line free by the same rule (`replacement_covered`). An order made
  before `rma_item` was is found from the RMA side (the RMA Item whose `sales_order_item` is the order line), so it needs no change. An RMA has no override. A free line from
  neither is refused.
- **After submit** (`check_raised_free_line`, the `before_update_after_submit` hook of Sales Order Item). When the Sales Order's
  Workflow has **Submit only through the Workflow** ticked, the order was approved before it was submitted, so ERPNext's **Update
  Items** may not raise the stock quantity (Qty times Conversion Factor, so a bigger UOM counts too) of a line Given Under
  Warranty; only the Warranty Approver Role may. The check is on the line, because Update Items saves each line before the
  order. A free line cannot be added after submit: Update Items copies only the
  Item's own fields onto a new line, and Frappe refuses a new line in any other save of a submitted order. Without that box nothing
  changes. See [Workflow guards](../workflow-guards.md#example-approve-every-order-with-a-free-warranty-part) for the Workflow that
  sends an order with a free line to the approver.
- **The visit time** (`labor_covered`). The labor is the **Labor Item** of Support Settings. Visit time on a claim's Task is not
  billable (`visits.default_billable`) when the Labor Item is covered by its Warranty Component on the claim's Issue Date, by the
  same rule as a part line (its component lists it, or the unlisted-parts component covers it, or a whole-unit coverage does). The
  Coverage Override does not change it. To give more time free, a person unticks **Billable** on the Timesheet's time rows (ERPNext's
  own field); the default is set once per new row, so that choice stays. With no Labor Item in Support Settings the time is billable.
- **Who approves.** The Warranty Approver Role of Support Settings; empty, the `warranty_approver` row, default Maintenance Manager (ERPNext's role for Warranty Claims and visits; it gives no right on manufacturing). A company that wants another approver role names it in Support Settings, or for every site in its app's `warranty_approver` row, and makes the Role Profile of its own that holds it (see [Rights by screen](rights-by-screen.md)).
- What the override does not do: it does not tick the lines, it does not cover lines added after the approver's save, and it does
  not make the visit time free. The
  approver ticks each line to give free. Payment for the lines that
  are charged is not part of this.
