# Providers and keys

Who gives [`track`](index.md) its live status, and where each one's secret key lives.

## Providers

A provider is a subclass of `hub_erp.shipping.tracking.provider.TrackingProvider` with `track(number, carrier)`. An
app lists it in its `hooks.py`, with no change to Hub Core:

```python
hub_erp_tracking_providers = {"Acme Track": "acme_custom.tracking.AcmeTrack"}
```

The providers are asked in the reverse of install order, so a company app's own comes before Hub Core's EasyPost. The
first one that is set up (`is_set_up`: by default, it has a key) and tracks the carrier (`tracks`) answers. With none,
the answer is the link only. A provider raises `TrackingError(code, message)` when it cannot answer. Any other error is
a bug: it goes to the Error Log, and the caller gets `bad_answer`.

## Keys

A provider's key is a company secret. `secrets/<env>.env` holds it, `just erpnext setup` writes it into the site's
config under `hub_erp_tracking_keys` (one key per provider name, `keys.py`), and the provider reads its own. The
site's config never reaches a browser. A blank key takes the provider out: its carriers are link-only. Hub Core's
key is `ERPNEXT_TRACKING_EASYPOST_API_KEY` ([Environment keys](../environment-keys.md)). A company app's provider writes
its key under its own name in its own setup step, and Hub Core's setup leaves it as it is.
