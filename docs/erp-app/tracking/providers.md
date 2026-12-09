# Providers and keys

Who gives [`track`](index.md) its live status, and where each one's secret key lives.

## Providers

A provider is a subclass of `hub_erp.shipping.tracking.provider.TrackingProvider` with `track(number, carrier)`. An
app lists it in its `hooks.py`, with no change to Hub Core:

```python
hub_erp_tracking_providers = {"Acme Track": "acme_custom.tracking.AcmeTrack"}
```

A provider that logs in with a key and a Secret Key sets `needs_secret = True`; it reads them as `self.key` and
`self.secret`, and `self.sandbox` is true when its row asks for its test server. It raises `TrackingError(code, message)` when it cannot answer. Any other error is a bug: it goes to the Error Log, and the
caller gets `bad_answer`.

## Tracking Settings

One record, in the Integrations sidebar ("Tracking"), for System Manager. It follows the shape of Geolocation Settings'
Address Services ([Maps](../maps/address-services.md#address-services-geolocation)): one **Tracking Services** table, one row for each
provider.

| Field | Is |
| --- | --- |
| Service | A name from `hub_erp_tracking_providers`. Hub Core ships `EasyPost` and `FedEx`. A provider may be on one row only |
| API Key | A Password field: stored encrypted, shown as asterisks, never logged, never sent to a browser and never in the `track` answer. The provider reads its own key on the server (`settings.py`). FedEx's is its project's API Key |
| Secret Key | A Password field, kept the same way, for a provider that logs in with two keys: FedEx's project Secret Key |
| Environment | `Production` (the default) or `Sandbox`, the provider's test server for test keys. FedEx has one; EasyPost tells a test key itself and ignores it |

Saving refuses a service no installed app lists, a service on two rows, a row with no key, and a row with no Secret Key
for a provider that needs one (`settings_check.py`). To
turn a provider off, an admin removes its row.

The Service list is the names under `hub_erp_tracking_providers`. On every install and migrate, Hub Core writes them
as the field's options (a Property Setter, `shared/provider_list.py`), the way it writes the Address services list of
Geolocation Settings and the Provider list of Tax Service Settings. No form script fills the list. After an app adds a
provider, run `bench migrate` to see it in the list.

## Which provider answers

The rows are asked in the order of the table, top to bottom (drag a row to change it). For a tracking number, the
first one that is set up (`is_set_up`: by default, it has a key) and tracks the number's carrier (`tracks`) answers. So a
company may keep FedEx above EasyPost: a FedEx number goes to FedEx, and a USPS, UPS or DHL number, which FedEx does not
track, to EasyPost. With none, the answer is the carrier's link only. A new site has no rows, so its answers are links only until
an admin adds one.
