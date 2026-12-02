# The framework's own links

The company's users see no link to the framework's documents, forum, support or code. Two parts:

- Site setup hides the Help menu rows (`help_menu/`) and turns onboarding off (`onboarding/`).
- `public/js/hide_frappe_links.js` (hook `app_include_js`) patches the Desk in the browser. It drops
  About and Frappe Support from the avatar menu on the Apps screen (`/desk`), where the framework writes them
  into `desktop.js` with no setting; empties the sidebar Help row's per-page docs links
  (`frappe.help.help_links`); and stops Desk drawing the docs links it reads from `documentation` on a
  DocType and `documentation_url` on a field and a Report: the Documentation row of a form, list, board
  and report menu, the Documentation button of an empty list, and the help icon and "View
  Documentation" card beside a field or table. It changes none of those values, so saving a DocType or
  a Report keeps them. Last, it takes links to the framework and the ERP hosts out of the page as it is drawn,
  for the ones written into a field's own text (a "Learn more" link goes, any other becomes plain
  text). Text being edited is left alone.

The script leans on how the framework version 16 builds those screens and patches no framework file. After a framework
upgrade, open the Apps screen's avatar menu, a form's menu (Item), a report's menu, an empty list and a
field and a table with a help icon, and check no framework link is back. CRM (`/crm`) is not covered.
The script is a public file of this app, so the image runs `bench build --app hub_erp` (see [Install
it in the ERP image](install.md#install-it-in-the-erp-image)).
