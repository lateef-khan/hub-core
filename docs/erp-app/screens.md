# Where the screens are

The app has one framework Module, **Hub ERP** (`modules.txt`). It has no sidebar, workspace page or drawer tile
of its own. Its hook `code_only_modules` tells the framework so and names the modules that carry its navigation:
Stock, Quality Management, Setup and System. A Hub ERP screen opens inside the sidebar that lists it.

`navigation/placements.py` says where each screen goes, in the places the ERP version 16 keeps that kind of work:

| Sidebar | Section | Screens |
| --- | --- | --- |
| Stock | main screens, after Delivery Note | Item Explorer, Exploded View |
| Stock | Reports | Same Spec Items |
| Quality | top, after Quality's own row | Service Desk (the Workspace) |
| Quality | Maintenance, after Maintenance Visit | Issue, Task, Warranty Claim, Warranty Coverage, RMA, Contractor Explorer, Assignment Offer |
| Quality | Reports | Installed Base, Service History, Issue Summary by Issue Type, Issue Analytics by Issue Type |
| Quality | Setup | Issue Type, Issue Priority, RMA Type, Resolution Type, Warranty Component, Warranty Use, Service Skill, Assignment Rule |
| Setup | Settings | Item Explorer, Exploded View, External Apps, Shop Catalog, Shop Finished Good Filter, File Document Type |
| Integrations | after Webhook | Tax Service, Geolocation (the row for Geolocation Settings), Tracking (Tracking Settings), AI (AI Settings) |
| System | Jobs, after Scheduled Job Log | Traces, AI Agents (AI Agent) |

Support is retired in v16: the ERP hides its tile in the dock, and Quality's Maintenance section is where it
keeps Maintenance Schedule and Maintenance Visit, so the warranty and service screens sit with them.
Warranty Claim, Issue and Task are the ERP's own DocTypes; Hub ERP adds their rows because no sidebar in view lists the first two, and a service agent should not have to look for Task in Projects.

`apply_navigation` (hook `after_install` and `after_migrate`) writes the rows as the site's layer of each
sidebar (a `Custom Sidebar` with no user, the layer the sidebar editor writes to), through the editor's own
calls `get_site_sidebar_layer` and `save_site_sidebar`. The ERP's rows are never copied or changed, so an
ERP update reaches the site as it always did. A row the layer already holds is left where it is, hidden or
moved, so a second run writes nothing. When the ERP no longer has the row a placement follows, the rows go at
the end of that sidebar. On a framework without sidebar layers the step does nothing.

The step also takes out of that layer each row that was added (`added`) and whose DocType, Page, Report or Workspace the site no
longer has, every time it runs. Such a row opens nothing, so no working row of a company or a person is touched, and a screen
Hub Core stops shipping leaves the sidebar by itself. A row that came with the ERP, a row that opens an address and a row whose
target is there stay.
