# Providers and keys

Who gives [`track`](index.md) its live status, and where each one's secret key lives.

## Providers

A provider is a subclass of `hub_erp.shipping.tracking.provider.TrackingProvider` with `track(number, carrier)`. An
app lists it in its `hooks.py`, with no change to Hub Core:

```python
hub_erp_tracking_providers = {"Acme Track": "acme_custom.tracking.AcmeTrack"}
```

It raises `TrackingError(code, message)` when it cannot answer. Any other error is a bug: it goes to the Error Log, and the
caller gets `bad_answer`.

## Tracking Settings

One record, in the Integrations sidebar ("Tracking"), for System Manager. It follows the shape of Geolocation Settings'
Address Services ([Maps](../maps.md#address-services-geolocation)): one **Tracking Services** table, one row for each
provider.

| Field | Is |
| --- | --- |
| Service | A name from `hub_erp_tracking_providers`. Hub Core ships `EasyPost`. A provider may be on one row only |
| API Key | A Password field: stored encrypted, shown as asterisks, never logged, never sent to a browser and never in the `track` answer. The provider reads its own key on the server (`settings.py`) |

Saving refuses a service no installed app lists, a service on two rows, and a row with no key (`settings_check.py`). To
turn a provider off, an admin removes its row.

The Service list has no fixed options: the server sends the names when the form loads, and the form sets them on the
table on `refresh`, after the table is drawn (`tracking_settings.js`). Set on `onload`, they reached no row and the list
was empty (v0.40.1). `browser-check/tracking_service_select.check.mjs` checks the list on a test site, in the table and
in the row's own form, for a new and a saved row: `SITE_URL=http://127.0.0.1:<port> npm run check:tracking`. It
refuses a site whose Tracking Settings has rows, and removes the row it adds.

## Which provider answers

The rows are asked in the order of the table, top to bottom (drag a row to change it). For a tracking number, the
first one that is set up (`is_set_up`: by default, it has a key) and tracks the number's carrier (`tracks`) answers. So a
company with a FedEx provider and a USPS provider may keep both on, and each number goes to the one that tracks its
carrier. With none, the answer is the carrier's link only. A new site has no rows, so its answers are links only until
an admin adds one.
