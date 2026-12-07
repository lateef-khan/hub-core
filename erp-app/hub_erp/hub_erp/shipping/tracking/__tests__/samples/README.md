# Provider samples

Answers of EasyPost's and FedEx's APIs, for the tests of `providers/easypost.py` and `providers/fedex.py`. Each is
copied as it is, never made up.

| File | Is | From |
| --- | --- | --- |
| `tracker.json` | A Tracker (`POST /v2/trackers`, test code `EZ1000000001`) | The response example of "Create a Tracker", <https://docs.easypost.com/docs/trackers>, read 2026-12-02 |
| `error_inactive_key.json` | HTTP 403 to a key EasyPost does not know | A call to `api.easypost.com` with a made-up key, 2026-12-02 (the docs give no example) |
| `error_parameter_required.json` | HTTP 422 to a call with a missing parameter | EasyPost's own Python client's recorded tests (`tests/cassettes/`), <https://github.com/EasyPost/easypost-python>, v10.9.1 |
| `fedex_token.json` | A token (`POST /oauth/token`) | The example values of the 200 answer's schema, <https://developer.fedex.com/api/en-us/catalog/authorization/v1/docs.html>, read 2026-12-07 |
| `fedex_error_not_authorized.json` | HTTP 401 to a login with keys FedEx does not know | The 401 example of the same page |
| `fedex_track.json` | A track answer (`POST /track/v1/trackingnumbers`) | Each field of the 200 answer's schema set to the schema's own example (an array holds one item), <https://developer.fedex.com/api/en-us/catalog/track/v1/docs.html>, read 2026-12-07. FedEx's page gives no whole example. The schema's examples hold a result and an `error` at once; the tests take the `error` out for a number FedEx knows |
| `fedex_error_token_expired.json` | HTTP 401 to a track call with an ended token | The 401 example of the Track page |
| `fedex_error_not_found.json` | HTTP 404 to a track call | The 404 example of the Track page |
