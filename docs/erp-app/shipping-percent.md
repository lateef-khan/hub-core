# Shipping %

The ERP's **Shipping Rule** gives each band (a Shipping Rule Condition) one fixed **Shipping Amount**. A price list such
as "up to 100 is a fixed fee, over 100 is 15% of the parts total" could not be written. Hub Core adds one field to the
band, **Shipping %**, so a band charges a fixed amount or a percent of the net total.

## What it does

- A band with a **Shipping %** above 0 charges `round(Net Total x Shipping % / 100, 2)`, a half cent up. The Net Total is
  the value the ERP already uses to pick the band (the order's net total in the company currency, before shipping).
- A band with no Shipping % charges its Shipping Amount, as the ERP does.
- The ERP still picks the band, adds the row to the taxes table with the rule's account and cost center, and converts it
  to the order's currency. The row is the rule's own, so the [tax service](tax-service.md) still sends it as freight.

Example, a rule calculated on **Net Total**:

| From Value | To Value | Shipping Amount | Shipping % |
| --- | --- | --- | --- |
| 0 | 10 | 5.00 | |
| 10.01 | 20 | 8.00 | |
| 20.01 | 50 | 10.00 | |
| 50.01 | 100 | 15.00 | |
| 100.01 | | 0 | 15 |

A 250.00 net total pays 37.50. A 35.00 net total pays 10.00.

## What a save refuses

- A band with both a Shipping Amount and a Shipping %. Leave the Shipping Amount at 0 in a percent band.
- A Shipping % in a rule that is not calculated on **Net Total** (Net Weight has no money to take a percent of, and Fixed
  has no bands).
- A negative Shipping %.

## How it is built

| the ERP or the framework built-in | Why it is not enough |
| --- | --- |
| Shipping Rule with Net Total bands | Each band has only a fixed amount, so "15% over 100" cannot be written |
| Several Shipping Rules, one per price | An order holds one rule, so the price cannot follow the net total |
| A Sales Taxes and Charges row of type On Net Total | It is a second row, not the Shipping Rule's own, so the tax service no longer sees it as freight |

- `shipping_percent/custom_fields.py` makes the Custom Field `shipping_percent` (Percent, "Shipping %") on Shipping Rule
  Condition on every install and migrate (`apply.py`, on a site with the ERP).
- `shipping_percent/percent_shipping_rule.py` is an `extend_doctype_class` of Shipping Rule (`hooks.py`). It overrides
  `get_shipping_amount_from_rules` (a band with a percent gives the percent; any other band is the ERP's own answer) and
  adds the checks to `validate` after the ERP's own.
- It holds for every company: a company sets only the bands of its own rules.
