# Service: a contractor's Purchase Orders and Purchase Invoices

A contractor user (a website user on the Portal Users of a contractor Supplier, see [contractors](contractors.md)) reads their own money at ERPNext's own portal rows **Purchase Orders**
(`/purchase-orders`) and **Purchase Invoices** (`/purchase-invoices`), read only: nothing here makes or changes a Purchase Order, an invoice or a payment. The two rows, their routes and
their role (Supplier) are ERPNext's, and Hub Core changes none of them. What changes is the page each row opens: for a contractor user it is a Vue page of Hub Core's, inside ERPNext's portal frame (the
portal's header, side menu and footer, with the row marked), as [Field Service](field-service.md) is. The page of one record under a row, `/purchase-orders/<order>` and
`/purchase-invoices/<invoice>`, is Hub Core's too. Field Service itself has no tab for any of it.

- **Who gets it.** Only a contractor user (`contractor_user.is_contractor_user`). A Supplier that is no contractor, a Customer and a guest are not answered by Hub Core: ERPNext's own list and page serve
  them as before, under ERPNext's own rules. The calls refuse a person with no contractor with the same "Field Service is for field staff and contractors" refusal as every contractor call
  (`contractor_user.check_contractor`), and the page, opened by its own name `/contractor_money`, says it is for contractors.
- **How an address gets to the page.** ERPNext's `website_route_rules` send `/purchase-orders` to its list and `/purchase-orders/<name>` to its `order` page. Frappe puts the rules of every app in one list, in the
  order the apps are installed (ERPNext, then Hub Core), and takes the first rule that matches (`frappe/website/path_resolver.py`, `get_website_rules`, then Werkzeug's `Map`). A Hub Core rule for the same
  address sits behind ERPNext's and never wins (checked on the pinned Werkzeug: for the same pattern the first rule answers). A `www` page of the same name is no way either: the route rule resolves the address
  before Frappe looks for a page file. So Hub Core uses Frappe's **`page_renderer` hook**: `PathResolver.resolve` asks the renderers of the hook before its own (static page, web form, document page, template page,
  print page, list page), and the first whose `can_render` says yes renders. `money_page.ContractorMoneyPage` says yes for an address whose first part is `purchase-orders` or `purchase-invoices` and a contractor user,
  and then renders the website page `www/contractor_money.html` (with `www/contractor_money.py`) under that address. It looks at the address first and reads the database only for these two, since Frappe asks it for
  every address. ERPNext's `website_redirects` and `website_path_resolver` hooks are not used: a redirect would change the address, and a path resolver would replace Frappe's for the whole site.
- **The frame.** `contractor_money.py` sets `show_sidebar`, so the portal's side menu shows around the app; Frappe marks the row whose address is the page's exactly, and a small script in the page marks the row of the first part
  of the address on the page of one record. A link from one row's page to the other's (an order's invoices, an invoice's Purchase Order) loads the page again, so the marked row and the title follow the address. The app (`frontend/src/pages/contractor_money/`) has no frame of its own but a red bar when the browser is offline. It uses the page's CSRF token and the shared request
  of Field Service (`field_service/lib/page_options.js`).
- **Purchase Orders** (`my_orders`): the submitted orders of the person's Suppliers, the newest first, in the tabs **To bill** (ERPNext's status To Receive and Bill or To Bill, so a Closed or On Hold order is not listed there) and
  **Billed**. A row has the order's number (a link), the job (customer and unit), the visit day, the amount, how much is billed, and a **PDF**. A draft and a cancelled order are not listed. The page for one order
  (`get_order`) has its status, amount, date and share billed, a job card (the job's number, a link to its Field Service screen, customer and unit), the Purchase Invoices that bill it (those the person may read), the lines and **Download PDF**.
- **Purchase Invoices** (`my_invoices`, `invoice_totals`): the submitted invoices, the newest first, in the tabs **Not paid** (money owed), **Paid** and **All**. Above them three totals: what is **Not paid**, what is **Overdue**
  (owed and past its due date) and what was **Paid in the last 30 days**. A row has the invoice (a link), the job, the invoice date, the due date, the amount, the status, when and by which check it was paid, and a **PDF**. **A draft invoice
  is not listed** (nor a cancelled one), and an invoice of no job shows the job as "-". The page for one invoice (`get_invoice`) has the lines, a job card (the job's number, a link to its Field Service screen, customer and unit, and
  its Purchase Order, a link), a payment card (the day, the check no., the amount of the payment and the other invoices the same payment pays) and **Download PDF**.
- **Both lists** are the shared virtual list ([the frappe-ui pages](../frappe-ui-pages.md#the-shared-list-a-list-that-loads-more-as-the-user-scrolls)): 20 rows a page, the next page asked for before the end of the list. One search
  box finds an order or invoice by the start of its number or by its job: the start of the job's number, customer, serial no or claim,
  or the customer's name (the Task search rule, [Search](../search.md)). The middle of a number finds nothing. The tab and the search are in the address.
- **The job** of an order is found by its Assignment Offer (`reference_name` is the visit, `purchase_order` the order), and the job of an invoice through its order's lines: Hub Core has no field for the visit on either
  document. A job the office took from the contractor shows its number and model, and no customer, and a search finds it only by the start of its number.
- **The PDF** is Frappe's print view, `/printview?doctype=...&name=...`, with no format named: it prints in the default print format of the document type (Customize Form / Print Format Builder, which the company already sets in
  ERPNext), else Standard. There is no setting for it. The print view asks ERPNext's own rule whether the person may read the document.
- **Who may read what** is ERPNext's own portal rule, not a rule of Hub Core: `get_parents_for_user("Supplier")` names the Suppliers whose Portal Users hold the person, and the lists read all of them, contractor or not: the pages
  replace ERPNext's for the person, so they show every record ERPNext showed. A person on a contractor Supplier and a Supplier that is no contractor sees both; a line of the other Supplier has no job and shows "-". One order or invoice must also pass `frappe.has_website_permission` (ERPNext's hook for Purchase Order and Purchase Invoice) and be submitted. Another company's order or invoice, a draft, and one that is not there all get the same refusal,
  "This invoice is not yours." or "This purchase order is not yours." ERPNext's own list (`get_transaction_list`) is not called: it sets the docstatus filter itself, so it lists drafts and cannot page a filtered list, and it returns only the fields of its own row.
- **Paid on and the check no.** ERPNext has no portal rule for payments: **Payment Entry has no `has_website_permission`**, so a Supplier user cannot read one. `money.payments_of` is the one narrow read: the submitted Payment
  Entries (type Pay) that reference an invoice of the person's Suppliers, with the date, the reference no. (the check no.) and the amount, read by the code without the person's right. It is
  asked only for invoices the person may read (it checks again whatever it is given), and the other invoices a payment pays are named only when the person may read them too. A payment made with a **Journal Entry** is not
  read, so such an invoice shows only "Paid", and the total "Paid in the last 30 days" leaves it out.
- **Draft invoices.** ERPNext still lets a Supplier make a draft invoice from its order on ERPNext's own `/purchase-orders` page (`make_purchase_invoice_from_portal`), which a contractor user no longer sees;
  the guard of [the invoice](contractors.md#the-purchase-invoice) stays for a Supplier that is no contractor.
- **Upgrade risk.** `get_parents_for_user` and `has_website_permission` are ERPNext internals, not a promised API, and the `page_renderer` hook and `frappe.local.path` are Frappe's: an update may rename them or change what they
  return. The calls to ERPNext are all in `money.py` and the renderer is one class in `money_page.py`, so a break is in two files. A renderer that Frappe cannot load is skipped with a line on the console, and the person
  gets ERPNext's own page. Each ERPNext or Frappe update needs a live test as a contractor user (open both rows, open an order and an invoice, open the PDF, see the row marked) and as a Supplier that is no contractor (ERPNext's own pages).

**Build.** See [The frappe-ui pages](../frappe-ui-pages.md#the-frappe-ui-pages-frontend): `npm run build` makes `public/frontend/contractor_money/contractor_money.js` and `.css`.

**Checking it.** `service/contractors/__tests__/test_money.py` (the five calls on a small fake database: the person's own Suppliers only, a contractor Supplier and one that is no contractor both read, drafts hidden, an invoice or an order of no job, the payment read limited to readable invoices, a person with no
contractor refused), `test_money_page.py` (which addresses and which people the renderer answers for) and `service/__tests__/test_contractor_money_page.py` (the website page's refusal and title) check the logic with Frappe mocked;
`OrdersPage.test.js`, `OrderScreen.test.js`, `InvoicesPage.test.js`, `InvoiceScreen.test.js`, `lib/money.test.js` and `main.test.js` check the screens. ERPNext's own functions are faked there, and the real ones run in the release
prod-copy test. None of these run on a site.
