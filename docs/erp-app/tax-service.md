# Tax service

The ERP works out sales tax from its Tax Rules and tax templates. The tax service adds one thing to that: for
a document with a tax row on one chosen account, a **tax provider** (Avalara first) works out the tax from the
ship-to address and the lines, and the amount goes into the row. The ERP does the rest: the totals, the General Ledger
entries, the print and the payment schedule. The code is in `hub_erp/tax_service/`.

## Built-ins checked first

| ERP or framework built-in | Why it is not enough |
| --- | --- |
| Tax Rule and Sales Taxes and Charges Template | They give a fixed rate per template. They stay: they decide when the row is on a document. They cannot ask a service for a rate that depends on the address and the goods |
| Item Tax Template and Tax Category | They change a rate or exempt an item for the ERP's rates. They carry no code a service understands, so they stay as they are and the Tax Group below carries the code |
| `exempt_from_sales_tax` on Customer, Quotation, Sales Order and Sales Invoice | Used as it is: a document or a customer ticked exempt gets 0 and makes no call |
| Shipping Rule | Used as it is: its charge is sent to the provider as a line of its own, whether the band charges a fixed amount or a [Shipping %](shipping-percent.md#shipping-) |
| The ERP's company-wise child table (Mode of Payment Account, Party Account, Item Default; India Compliance's GST Settings credentials) | Used as it is: a Companies table with a `company` column and that company's values. A Single with one set of values would share one provider account and one Tax Account (an Account belongs to one company) between all companies |
| The framework's Geolocation Settings (a provider picked from a list) | The shape of the shared Provider field of Tax Service Settings. It is for addresses, not tax |
| The ERP 16's TaxJar code (removed) and the framework's `taxjar_integration` app | They write an Actual tax row and let the ERP total it. This does the same for any provider |

## Tax Service Settings

One record, in the Integrations sidebar ("Tax Service"). It follows the ERP's company-wise table (the shape of
Mode of Payment's accounts, Party Account and Item Default, and of the per-company credentials table in India Compliance's
GST Settings): the shared values sit on the record, and a **Companies** table holds one row for each company.

| Field | Is |
| --- | --- |
| Provider | A name from `hub_erp_tax_providers` (below). Avalara ships with Hub ERP. One for every company |
| Shipping Tax Group | The Tax Group whose code goes with a Shipping Rule's charge (Avalara: `FR020100`). Shared: a Tax Group's code is the provider's, not the company's |
| Companies | One row for each company that uses the service. A company may be on one row only |

A row of the Companies table:

| Field | Is |
| --- | --- |
| Company | The company the row is for. A document is priced with the row of its company |
| Enable Tax Service | Off: nothing runs for the company's documents, as if it had no row |
| Environment | Sandbox or Production |
| Account ID, License Key (a Password field), Company Code | The provider's login and the company it files this company's sales under. The key is stored encrypted and never logged. Two companies may share one Account ID with different Company Codes, or use separate accounts |
| Tax Account | An account of that company, the account of its tax row. This is the switch: no field is added to the tax templates |
| Report sales to the tax service | Off by default. See "Reporting" |

A company with no row, or its row off, keeps the ERP's taxes: no call is made, no mark is set, and its invoices
are not reported.

When a row is on, saving the settings checks that the provider is listed and the row has its Account ID, License
Key, Company Code and a Tax Account of its company. Each row that is on is checked on its own, and a row that is off
may be empty.

## Estimates

The `validate` hook of Quotation, Sales Order and Sales Invoice (`estimate.set_tax`) runs, for each save and for a
submit:

1. The document's company has no row in Tax Service Settings, or its row is off: nothing happens.
2. The tax table has no row on the company's Tax Account: nothing happens (the ERP's Tax Rule and template did not put one there,
   so the document is not taxed by the service). A "Tax not checked" mark left from an earlier save is cleared.
3. The document or its Customer is ticked exempt: the row is set to 0, and the provider is not asked.
4. Otherwise the provider is asked for an estimate, and the answer goes into the row as an **Actual** amount. For
   Avalara that is a `SalesOrder` transaction with `commit` off, filed under the ERP name of the document.
   AvaTax keeps nothing for it, so a second save asks again. A credit note is asked about its lines (negative
   amounts), so it gives back the tax of what is returned, not the invoice's whole tax: for Avalara a `ReturnOrder`
   with `commit` off, taxed as of the invoice it returns.
5. The ERP's `calculate_taxes_and_totals` and its payment schedule check run again with the new amount.

The ERP's **Update Items** on a submitted Sales Order changes its lines and saves it without `validate`. The Sales
Order's `before_update_after_submit` hook (`estimate.update_tax`) asks again, as above, when the lines changed or
the order has the mark. Update Items is the only save of a submitted order that may change its tax (the framework refuses a
changed tax on any other save after submit), so any other save (a new delivery date, say) asks nothing, and a marked
submitted order is cleared by Update Items again once the service answers.

The request is built in `request_builder.py`: the ship-to is the document's shipping address (else its billing
address), the ship-from is its company address (else the company's default), each item row is a line with its Tax
Code, and the charge of the Shipping Rule is a line of its own. A state typed in full ("Washington") goes as its
code from the state list (`state_list/`, ISO 3166-2: `WA`, and `ON` for Ontario); one the list does not know goes as typed. A document with no shipping address, or one with no country and no ZIP code (or city and state), cannot
be priced: it is saved with the mark, as when the service is down.

### When the service is down

A call that fails or times out (10 seconds) is not an error on the save. The document saves with **Tax not checked**
ticked, and the user gets a message. The row keeps the tax of the last good save (a new document has none yet, so 0).
A Quotation can wait. A Sales Order or a Sales Invoice with the mark cannot be submitted (`before_submit`), and a
Payment Request (the payment link) for one is refused, so no customer pays an amount with no tax. Saving the document
again when the service answers clears the mark (for a submitted Sales Order, Update Items again).

## Tax Groups and tax codes

A provider taxes goods by its code (Avalara: `P0000000` for general goods, `FR020100` for freight). The codes are
kept off the Item:

- **Tax Group** (Accounting sidebar, Taxes, after Tax Rule) has a name and one **Tax Code**: the code, for the provider
  chosen in Tax Service Settings. A change of provider means typing the codes again on the Tax Groups. Items are never
  touched. The help text says "code sent to the tax service", so it is not mixed up with the ERP's Tax Category or Item
  Tax Template.
- **Item Group** has a default **Tax Group**. **Item** has its own, on its Tax tab under the Taxes table. Empty means it
  follows the Item Group.
- The lookup (`tax_codes.tax_code_for`) takes the Item's Tax Group, else its Item Group's, else the nearest Item Group
  above that names one (as the ERP's Item Tax does), else no code, which the provider answers with its default. A
  Tax Group whose Tax Code is blank gives no code too.

A new site starts with no groups. The accountant names the codes later.

## Reporting

With **Report sales to the tax service** on (Sales Invoice only):

| Event | Call | Avalara |
| --- | --- | --- |
| Submit | commit | `SalesInvoice`, `commit` on, code = the invoice name, through CreateOrAdjustTransaction |
| Cancel | void | `DocVoided` on that code, for the `SalesInvoice` (or, for a credit note, the `ReturnInvoice`). A sale the service never had counts as void |
| Submit of a credit note | refund | `ReturnInvoice`, negative amounts, `referenceCode` = the invoice it returns, taxed as of that invoice's date (`taxOverride` `TaxDate`), through CreateOrAdjustTransaction |

A refused call stops the submit or the cancel. The call is made before the other hooks of the submit or the cancel, but
it is not undone with them. When a later hook or the database stops the submit, the service keeps the sale; a second
submit changes it (CreateOrAdjustTransaction) and is not refused. When one stops the cancel, the sale stays void in the
service while the invoice stays submitted in the ERP. An invoice with no row on its company's Tax Account, or an exempt one, is
not reported. Off (the default) is for a company whose invoicing system does the reporting: the provider is only
asked for estimates.

## Adding a provider

A provider is a subclass of `hub_erp.tax_service.provider.TaxProvider` with `estimate`, `commit`, `void` and `refund`.
An app lists it in its `hooks.py`, and Tax Service Settings offers it, with no change to Hub ERP:

```python
hub_erp_tax_providers = {"Acme Tax": "acme_custom.tax.AcmeTax"}
```

On every install and migrate, Hub Core writes the listed names, with an empty choice first, as the options of the
Provider field (a Property Setter, `shared/provider_list.py`), as it does for the Tracking Settings and Geolocation
Settings lists. So run `bench migrate` after an app adds a provider. A saved Provider that is not in the list is refused.

A provider raises `hub_erp.tax_service.types.tax_service_error.TaxServiceError` when it cannot answer. Its message is shown
to the person who saves the document, so it never holds a key or a request body. It gets the credentials of Tax Service
Settings as a `ProviderSettings`.

## Avalara

`providers/avalara.py` uses Avalara's Python SDK (PyPI `Avalara`, pinned in `pyproject.toml`, and installed by the
Dockerfile line in [Install](install.md#install-it-in-the-erp-image)), with a 10-second timeout on every call. Its tests use a stand-in
for the SDK's client. `__tests__/test_live_avalara.py` calls Avalara's sandbox and is skipped unless
`AVALARA_SANDBOX_ACCOUNT_ID`, `AVALARA_SANDBOX_LICENSE_KEY` and `AVALARA_SANDBOX_COMPANY_CODE` are in the environment.

## Install

`hooks.py` runs `tax_service.apply.apply_tax_service` as `after_install` and `after_migrate`, on an ERP site. It
makes the `tax_not_checked` field on Quotation, Sales Order and Sales Invoice and the `tax_group` field on Item and Item
Group (the framework's `create_custom_fields`, so a second run changes nothing). The sidebar rows of Tax Group and Tax Service
Settings are written by `navigation.apply` (see `navigation/placements.py`).
