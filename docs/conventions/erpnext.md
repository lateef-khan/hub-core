# The ERP and the framework

The ERP is ERPNext, and the framework under it is Frappe. Elsewhere, prose says "the ERP" and "the framework".

- For every ERP change, use the ERP's or the framework's built-ins first (existing DocTypes, settings, reports, standard practice).
  Add custom code only when no built-in fits, and say which built-ins you checked and why each does not fit.
- This repo ships framework and ERP skills in `.claude/skills/` (`frappe-core-*`, `frappe-impl-*`, `frappe-syntax-*`,
  `frappe-errors-*`, `frappe-agent-*`, `frappe-ops-*`, `frappe-testing-*`). Use them for ERP work.
- A background job started once per record (from a document hook on save, insert or submit) uses a merged job
  (`shared/merged_jobs.py`, [docs/erp-app/merged-jobs.md](../erp-app/merged-jobs.md)), never a bare `frappe.enqueue`.
- A job started by a button or a settings save uses `frappe.enqueue` with a fixed `job_id` and `deduplicate=True`.
- Outside data in `hub_erp` enters through a pydantic model: see [outside-data.md](outside-data.md).
