# The UI-kit pages (`frontend/`)

Apps that are built with UI-kit (Desk pages, the website page Field Service, and parts of a Desk form) share one project, `frontend/`: its own npm package (Vue, UI-kit, Tailwind 3, Vite;
`package-lock.json`), with one folder for each page in `src/pages/` and what they share in `src/shared/`. Field Service
(`src/pages/field_service/`, a website page, see [Service: Field Service](../service/field-service.md#service-field-service)) is the first.
`src/pages/contractor_money/` is a second website page: the Purchase Orders and Purchase Invoices of everyone who is shown the portal rows for them (a Supplier user, contractor or not, and a desk user) (see [Service: a contractor's Purchase Orders and Purchase Invoices](../service/contractor-money.md)). It uses a few of Field Service's helpers (`field_service/lib/`).
`src/pages/customer_360/` is not a page either: it is the summary at the top of the Customer form (see [Service: the Customer summary and search](../service/customer-360/summary.md)), mounted by `public/js/customer.js` with `mountPart`.
`src/pages/address_suggestions/` is not a page either: it is the list of address suggestions under every Address Line 1 box,
in the Desk and the shop (see [Maps: Address suggestions](../maps/address-suggestions.md#address-suggestions-geolocationautocomplete)), mounted by
`public/js/address_autocomplete.js` with `mountPart`.
`src/pages/coverage_list/` is not a page: it is the list of a coverage's components, a part of the forms and the dialog that show a
coverage (see [Warranty components](../service/warranty-coverage.md)), mounted by `public/js/service_coverage.js` with `mountPart`.
`src/pages/list_search_why/` is not a page: it is the line beside each row that a list's one search box found, which says what
found it (see [List search](../search/list-search.md)), mounted by `public/js/search/list_search.js` with `mountPart`. One app
fills every row's line, and each new draw of the rows takes the app before it down.

## Pages

- [The project: files, look and build](project.md): Where each file is, the look, keeping styles out of Desk, padding, adding and building a page
- [Getting data](getting-data.md): The one data module: read, act, ask first, call
- [Keys, defaults and clearing](data-keys.md): Key names, the store defaults, clearing on a change, and the lint rule
- [The shared list (a list that loads more as the user scrolls)](shared-list.md): `VirtualList.vue`, used by the Desk and the UI-kit pages
