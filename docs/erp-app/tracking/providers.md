# Providers and keys

Who gives [`track`](index.md) its live status, and where each one's secret key lives.

## Providers

A provider is a subclass of `hub_erp.shipping.tracking.provider.TrackingProvider` with `track(number, carrier)`. An
app lists it in its `hooks.py`, with no change to Hub Core:

```python
hub_erp_tracking_providers = {"Acme Track": "acme_custom.tracking.AcmeTrack"}
```

A provider says `needs_key` (true by default). A provider that needs none is set up as soon as it has an enabled row.
It raises `TrackingError(code, message)` when it cannot answer. Any other error is a bug: it goes to the Error Log, and the
caller gets `bad_answer`.

## Tracking Settings

One record, in the Integrations sidebar ("Tracking"), for System Manager. It follows the shape of Geolocation Settings'
Address Services ([Maps](../maps.md#address-services-geolocation)): one **Tracking Services** table, one row for each
provider.

| Field | Is |
| --- | --- |
| Service | A name from `hub_erp_tracking_providers`. Hub Core ships `EasyPost`. A provider may be on one row only |
| Enabled | Off: the provider is passed over and its key is kept |
| API Key | A Password field: stored encrypted, shown as asterisks, never logged, never sent to a browser and never in the `track` answer. The provider reads its own key on the server (`settings.py`) |

Saving refuses a service no installed app lists, a service on two rows, and an enabled row of a provider that needs a key
and has none (`settings_check.py`). A row that is off may be empty.

## Which provider answers

The enabled rows are asked in the order of the table, top to bottom (drag a row to change it). For a tracking number, the
first one that is set up (`is_set_up`: by default, it has a key) and tracks the number's carrier (`tracks`) answers. So a
company with a FedEx provider and a USPS provider may keep both on, and each number goes to the one that tracks its
carrier. With none, the answer is the carrier's link only. A new site has no rows, so its answers are links only until
an admin adds one.
