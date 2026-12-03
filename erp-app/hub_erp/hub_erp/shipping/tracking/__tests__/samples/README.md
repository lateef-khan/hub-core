# EasyPost samples

Answers of EasyPost's API, for the tests of `providers/easypost.py`. Each is copied as it is, never made up.

| File | Is | From |
| --- | --- | --- |
| `tracker.json` | A Tracker (`POST /v2/trackers`, test code `EZ1000000001`) | The response example of "Create a Tracker", <https://docs.easypost.com/docs/trackers>, read 2026-12-02 |
| `error_inactive_key.json` | HTTP 403 to a key EasyPost does not know | A call to `api.easypost.com` with a made-up key, 2026-12-02 (the docs give no example) |
| `error_parameter_required.json` | HTTP 422 to a call with a missing parameter | EasyPost's own Python client's recorded tests (`tests/cassettes/`), <https://github.com/EasyPost/easypost-python>, v10.9.1 |
