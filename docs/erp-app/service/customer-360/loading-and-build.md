# Paging, look, build and tests

- **Long lists load as you scroll.** Machines and History are cards of a fixed height that draw only the rows on screen, in the shared virtual list
  (`public/js/virtual_list/`, see [The UI-kit pages](../../frappe-ui-pages/index.md)), and ask the server for the next page before the end:
  `customer_360.machines_page(customer, start)` (units by Item Code, then Serial No; the open case, claim and return are read for the units of the page only)
  and `history_page(customer, start)`. A page is `{rows, next_start}` of 20 rows (a page of Machines has the `total` too) (a caller can ask for fewer, at most 100). `get`, which the summary reads first, has the counts of Right now (count queries), the open orders,
  the header and the first page of Machines; the History card asks for its first page when it is drawn, so the summary does not wait for it. A customer with thousands of units is no longer cut to 500.
  `history_page` reads the History at the database (`service/customer_history.py`): each source is one query, newest first, that starts right after the last
  row of the page before (its day, source, date, document and unit, which `next_start` holds) and stops a row past the page; the page merges them. So a page
  reads one page from each source, never the whole history, and nothing is cut: every unit and every case of the customer comes in turn.
  A source finds the customer's units by a subquery on Serial No `customer`, not by a list of them, and reads the lines of a return or a Maintenance Visit
  for the rows of its page only, so a page costs the same for a customer with 5 units or 5,000. RMA Item `serial_no` and `replacement_serial_no` are indexed for it, and each is read by its own half of a `union`, so each uses its index.
- **Look and build.** A UI-kit app, on the shared setup of `frontend/` (see [The UI-kit pages](../../frappe-ui-pages/index.md)): `frontend/src/pages/customer_360/`, built into
  `public/frontend/customer_360/` by `bench build`, and drawn into the form with `mountPart`. UI-kit draws it: `Avatar`, `Button`, `Badge`,
  `Alert` and `Skeleton`, in UI-kit's colours, which are the Espresso tokens Desk shares. No shop theme, no custom colours. Its logic (chips, links,
  timeline, steps, the paged list) is plain modules in `lib/` with tests; the components have tests too (`App.test.js`). `@framework/ui` is not used: none of
  its components fits (its `ActivityTimeline` is the comments and versions of one document, and the History is a merge of events of many).
  The form script gives the app `call` (`get`, `machines_page`, `history_page`), `xcall` (a step asks any whitelisted method for its draft), `openDraft`, `newCase`, `formLink`, `formatDate` and `today`.
- **Old sites.** Hub Core keeps no migration code for the removed page. A site that had the page keeps its Page record, its row in the Selling
  sidebar and the "Customer 360" shortcut of the Service Desk Workspace until they are deleted once by hand.

**Checking it.** `service/__tests__/test_customer_360.py` and `test_customer_history.py` (the framework mocked), `frontend/src/pages/customer_360/` (`npm test` in `frontend/`: the logic and the
components) and `public/js/__tests__/customer.test.js` and `customer_list.test.js` (`npm test` here: the Desk scripts). On a test site: `bench --site erp run-tests --module hub_erp.service.__tests__.test_live_customer_360`.
