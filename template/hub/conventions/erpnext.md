# The ERP

- Say "the ERP" and "the framework": [naming.md](naming.md).
- For every ERP change, use the built-ins of the ERP or the framework first (existing DocTypes, settings,
  reports, standard practice). Add custom code only when no built-in fits, and say which built-ins you
  checked and why each does not fit.
- The repo ships the framework and ERP skills in `.claude/skills/` (`frappe-core-*`, `frappe-impl-*`,
  `frappe-syntax-*`, `frappe-errors-*`, `frappe-agent-*`, `frappe-ops-*`, `frappe-testing-*`). Use them for
  ERP work.
- A background job started once per record (from a document hook on save, insert or submit) uses a merged
  job (`hub_erp.shared.merged_jobs`; Hub Core's `docs/erp-app/merged-jobs.md`), never a bare
  `frappe.enqueue`.
- A job started by a button or a settings save uses `frappe.enqueue` with a fixed `job_id` and
  `deduplicate=True`.
- Outside data enters through a pydantic model: [outside-data.md](outside-data.md). Python rules:
  [python.md](python.md). Scripts and pages: [javascript.md](javascript.md).
