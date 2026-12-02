# Site defaults

`hooks.py` runs `site_defaults.apply_site_defaults` as `after_install` and `after_migrate`, so there is
no step to run by hand. It changes three things, and a second run saves nothing:

- **No update pop-up.** System Settings `disable_system_update_notification` is set to on. The framework
  then shows no "New updates are available" pop-up to System Managers
  (`frappe.utils.change_log.check_for_update`, the scheduler job). Only that one field is written,
  so this works on a new site before the setup wizard, when `language` and `time_zone` are still empty.
- **Chrome makes the PDFs.** Print Settings `pdf_generator` is set to `chrome`, once: the site default
  `hub_erp_pdf_generator_chrome_made` records that it was done, so a company that picks another PDF
  generator later keeps its choice. An existing site gets it on its next `bench migrate`. The ship
  queue's "Print pick sheets" calls the framework's `download_multi_pdf` with no print format, so the framework takes
  the engine from this setting, and a format made for Chrome is cut off under wkhtmltopdf. Chromium
  itself is set up as "PDFs and Chromium" in [install.md](install.md) says.
- **No "About" in CRM's menu.** Only when the `crm` app is installed: in FCRM Settings, the
  `dropdown_items` row with `name1` = `about` and `is_standard` set (CRM v1.87.0, `crm/hooks.py`
  `standard_dropdown_items`) gets its `hidden` box checked. Other rows are left as they are. With no
  CRM, or no such row, it does nothing and raises no error. CRM's own migrate keeps the box as set.
  When CRM is installed after hub_erp, the box is set on the next `bench migrate`.

A company that wants the pop-up, or CRM's "About", must not install hub_erp, or must undo the setting in
its own app after hub_erp's `after_migrate` (its hook runs later, since the company app installs after
hub_erp).
