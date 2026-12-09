# Tracking

The live status of a parcel, by its tracking number, for any carrier. One function asks it,
`hub_erp.shipping.tracking.api.track`. The Tracking card on the Delivery Note calls it, and so can an AI agent
through the ERP's MCP tool `call_method`. A **provider** (EasyPost, or FedEx for FedEx numbers) gives the status. With no provider set
up for the carrier, the answer is the carrier's own tracking link only. Nothing is saved on any document. The code is in
`hub_erp/shipping/tracking/`.

- [The answer](answer.md): The one shape `track` gives for every carrier, and its status list
- [Providers and keys](providers.md): How an app adds a provider, Tracking Settings (each provider's key and the order they are asked), and which one answers
- [EasyPost](easypost.md): Hub Core's provider for USPS, UPS, FedEx and DHL, its key, its cost and the calls it makes
- [FedEx](fedex.md): Hub Core's provider for FedEx numbers, through FedEx's own Track API: its setup, its login and the calls it makes
- [Who may ask, and the AI agents](agents.md): The `tracking_lookup` right, and how a company lets an agent track a parcel

## Built-ins checked first

| ERP or framework built-in | Why it is not enough |
| --- | --- |
| Delivery Note's Transport Receipt No (`lr_no`) and Transporter | Used as they are: the number and the carrier. They hold no status |
| The ERP's Shipment DocType, with its `tracking_status` and `tracking_url` | Filled only by the ERP's own carrier apps when they book a label. It saves the status, and nothing asks again. Here the status is read live each time and saved nowhere |
| The framework's Integration Request | It logs a call that changes data at another service. A read that runs each time a form opens would fill it with rows |
| The framework's cache (`frappe.cache`) | Not used for the answer: each look asks again (below). EasyPost keeps only its tracker id there ([EasyPost](easypost.md)), FedEx only its login token ([FedEx](fedex.md)) |
| Geolocation Settings and Tax Service Settings (a provider picked from a list, its key in a Password field) | Their shape is used: Tracking Settings is a table of providers, one row each with its key, ordered like the Address Services. Neither holds a tracking provider, and the Tax table is one row for each company, which tracking has no use for |
| Permission Type (a custom right, framework 16) | Used: `tracking_lookup` on Delivery Note, for the AI agents |

## Which carrier

In this order (`carriers.py`):

1. `carrier`, when given: a carrier's name in it ("FedEx Ground" is FedEx), or a Transporter (a Supplier). A
   Transporter is read through the company's carrier texts (`hub_erp_carrier_transporters`, see
   [Fulfillment points](../fulfillment-points.md)), then through its Supplier Name.
2. The Transporter of the newest Delivery Note, not cancelled, whose Transport Receipt No is the number.
3. The shape of the number: `1Z` and 16 letters or digits is UPS; 22 digits from `91` to `95` (with or without
   `420` and a ZIP code before them), or two letters, nine digits and `US`, is USPS; 12 or 15 digits is FedEx; 10
   digits is DHL.

Hub Core knows FedEx, USPS, UPS and DHL, and the public link of each. A number of no known carrier has no link.

## Asked live

Each call asks the provider. No answer is kept, so each open of the form and each press of Refresh shows the status
the provider has now.

## The Tracking card

`public/js/delivery_note_tracking.js` puts the card at the top of the Delivery Note's first tab, under the title
Tracking, when the note has a tracking number. The card is a UI-kit app (`frontend/src/pages/tracking_card/`,
see [The framework UI kit pages](../frappe-ui-pages/index.md)). It asks `track` with the number and the note's Transporter
when the form opens, and shows the carrier and the number, a status badge, the estimated delivery, the last update,
"All events", "Open on <carrier>" (a new tab) and Refresh, which asks `track` again. A link-only answer says live status is not set up, and a
failure shows its message.
