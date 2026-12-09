# EasyPost

Hub Core's EasyPost provider (`providers/easypost.py`): EasyPost's Trackers API. It tracks USPS, UPS, FedEx and DHL
Express, under EasyPost's carrier texts `USPS`, `UPS`, `FedEx` and `DHLExpress`. A number whose carrier Hub Core did
not find is not sent: its answer has no link and no status. EasyPost's facts below were read on 2026-12-02.

## Key

An admin adds an `EasyPost` row to the Tracking Services table of Tracking Settings and types the key in its API Key field
(see [Providers and keys](providers.md#tracking-settings)). With no row, EasyPost is off, and every carrier's
answer is its link only. The key goes as HTTP Basic, the key as the user and no password
(<https://docs.easypost.com/docs/authentication>). A test key answers only EasyPost's test numbers, `EZ1000000001`
(pre_transit) to `EZ7000000007` (unknown); a real number gives `TRACKER.INVALID_TEST_CODE`
(<https://docs.easypost.com/docs/trackers>). A test key costs nothing.

FedEx (and some other carriers) track only when the company has added its own FedEx account in EasyPost. Without it,
EasyPost answers `TRACKER.NO_CARRIER_ACCOUNT`, which the card shows as "cannot track FedEx parcels"
([Understanding Trackers](https://support.easypost.com/hc/en-us/articles/360044353091-Understanding-Trackers)).
Hub Core's [FedEx](fedex.md) provider tracks FedEx numbers without that account.

## What it costs, and the calls it makes

- EasyPost bills a tracker **when it is made**: 3 cents for USPS, 2 cents for other carriers. A tracker is free with a
  label bought through EasyPost
  ([Billing & Payments](https://support.easypost.com/hc/en-us/articles/360042414212-Billing-Payments),
  [Understanding Trackers](https://support.easypost.com/hc/en-us/articles/360044353091-Understanding-Trackers)).
- A second `POST /v2/trackers` with the same tracking code and carrier, within three months, gives the first tracker
  back and bills nothing. The same code with another carrier is a new tracker, billed again
  (<https://docs.easypost.com/docs/trackers>, "Create a Tracker").
- `GET /v2/trackers/{id}` reads a tracker. EasyPost bills only a tracker that is made, so it bills nothing.

So the cheapest correct path is:

1. The tracker's id (`trk_...`) is kept in the framework's cache for a year, under the carrier text and the number.
2. A number with a kept id is read with `GET /v2/trackers/{id}`: no bill.
3. A number with none, or whose tracker EasyPost no longer has (404), is made with `POST /v2/trackers`, with
   `{"tracker": {"tracking_code": ..., "carrier": ...}}`. It bills once, the first time; within three months a second
   one is free, so a lost cache costs nothing.
4. The carrier is always sent, and always the same text, so a second create matches the first. Hub Core never asks
   EasyPost to guess the carrier.

The list call (`GET /v2/trackers?tracking_codes[]=`) is not used: it looks back only one month by default, and list
calls are limited to five a second
([Rate limiting](https://docs.easypost.com/guides/rate-limiting-guide)). Hub Core keeps no answer
([Asked live](index.md#asked-live)): each open of a form and each Refresh reads the tracker again, which bills nothing.

## How a tracker reads

| EasyPost `status` | Hub Core's `status` |
| --- | --- |
| `pre_transit` | `pre_transit` |
| `in_transit`, `available_for_pickup` (waiting at a pickup point) | `in_transit` |
| `out_for_delivery` | `out_for_delivery` |
| `delivered` | `delivered` |
| `return_to_sender` | `returned` |
| `failure`, `cancelled` | `exception` |
| `error`, `unknown`, and any status EasyPost adds later | `unknown` |

- **Events**: `tracking_details`, oldest first at EasyPost, turned newest first. Each event's time (`datetime`, the
  event's local time with its offset, or UTC) is written in the site's time zone. Its place is the city, state and
  country; its words are `message`.
- **Estimated delivery**: the carrier's own day at the destination (`carrier_detail.est_delivery_date_local`, and
  its time when given), else `est_delivery_date` in the site's time zone.
- **Status text**: the newest event's words, else `status_detail` as words.

## Failures

A call times out after 10 seconds. An answer of 429, 502, 503 or 504 is asked again, a tracker's create too (a
second create gives the first tracker back), through the shared `HttpSession`
([Outside data](../../../template/hub/conventions/outside-data.md)); the table reads the last answer. EasyPost's error is `{"error": {"code", "message", "errors"}}`
(<https://docs.easypost.com/docs/errors>). The answer's message names EasyPost's code, never its key or the body.

| EasyPost answer | `failure.code` |
| --- | --- |
| HTTP 401 or 403 (a key it does not know: `APIKEY.INACTIVE`) | `refused_key` |
| HTTP 402, or `TRACKER.NO_CARRIER_ACCOUNT` | `not_set_up` |
| HTTP 429 | `rate_limited` |
| HTTP 500 and up, a timeout, no network | `unavailable` |
| An answer that is not a tracker | `bad_answer` |
| Any other refusal (`TRACKER.NOT_FOUND`, `TRACKER.INVALID_TEST_CODE`, `TRACKER.NO_CARRIER_FOR_CODE` and the like) | `not_found` |

## Tests

`__tests__/test_easypost.py` reads EasyPost's own sample answers (`__tests__/samples/`, each with its source in that
folder's `README.md`). No test calls EasyPost.
