# FedEx

Hub Core's FedEx provider (`providers/fedex.py`): FedEx's own Track API, which FedEx's portal now calls Basic
Integrated Visibility. It tracks FedEx numbers only (Express, Ground, Home Delivery, Ground Economy). It needs no
EasyPost account. FedEx has no Python client of its own, so Hub Core calls the REST API. FedEx's facts below were read on 2026-12-07 from
<https://developer.fedex.com/api/en-us/catalog/track/v1/docs.html> (Track),
<https://developer.fedex.com/api/en-us/catalog/authorization/v1/docs.html> (login),
<https://developer.fedex.com/api/en-us/guides/ratelimits.html> (limits) and
<https://developer.fedex.com/api/en-us/get-started/shipper.html> (setup).

## Set up

1. Sign in at <https://developer.fedex.com> with a FedEx user ID. Under My Projects, create an organization for a
   company that "Ships with FedEx".
2. Under My Projects, APIs, create an API project and pick Basic Integrated Visibility (the Track API).
3. Test keys: the project's API keys tab, under Test Key, shows its API Key and Secret Key. In Tracking Settings add a
   row with Service `FedEx`, the API Key, the Secret Key and Environment `Sandbox`. FedEx's sandbox gives set answers
   for its mock numbers ("Mock Tracking Numbers for FedEx Express and FedEx Ground" in
   <https://developer.fedex.com/api/en-us/guides/api-reference.html>, such as `672516444422`, delivered).
4. Production keys need a FedEx shipping account: an admin adds its account number under Manage Organization, and that
   number moves the project to production. The Production key tab then shows the production API Key and Secret Key,
   once. Put them in the row, with Environment `Production`.
5. Put the FedEx row above an EasyPost row, so FedEx numbers go to FedEx and the other carriers to EasyPost
   ([Which provider answers](providers.md#which-provider-answers)).

A FedEx row with no Secret Key is refused on save. FedEx lists a fee only for Advanced Integrated Visibility (its webhooks), which Hub Core does
not use.

## The calls it makes

The server is `https://apis.fedex.com`, or `https://apis-sandbox.fedex.com` for a row set to Sandbox.

1. **Login.** `POST /oauth/token`, a form: `grant_type=client_credentials`, `client_id` (the API Key) and
   `client_secret` (the Secret Key). FedEx answers with a bearer `access_token` and `expires_in`, in seconds (one
   hour).
2. **The token is kept.** It stays in the framework's cache for its life less a minute, under a SHA-256 of the server
   and the two keys, so new keys or the other server log in again, and the cache key holds no key. FedEx refuses
   logins from one address that asks more than 3 times a second for 5 seconds, or once a second for 2 minutes: for 10
   minutes, each login gets 403.
3. **Track.** `POST /track/v1/trackingnumbers` with `Authorization: Bearer <token>` and
   `{"includeDetailedScans": true, "trackingInfo": [{"trackingNumberInfo": {"trackingNumber": ...}}]}`. FedEx takes up
   to 30 numbers a call; the card and an agent ask one.
4. **A refused token.** A track call answered 401 (a token FedEx ended early) gets one new token and is asked once
   more.

A project may make 100,000 track calls a day and 1,400 calls in 10 seconds; past either, FedEx answers 429. Each open
of the card and each Refresh is one track call ([Asked live](index.md#asked-live)).

## How a result reads

Hub Core reads the first result of the number. FedEx gives two when it has two shipments under one number.

| FedEx status code (`latestStatusDetail.derivedCode`, else `code`) | Hub Core's `status` |
| --- | --- |
| `OC` (label data sent), `MD` (manifest data), `DS` (pickup vehicle dispatched), `PD` (pickup delayed) | `pre_transit` |
| `DO`, `PU`, `IP`, `IT`, `AF`, `AR`, `DP`, `TR`, `DR`, `PM`, `CH`, `AC`, `OX`, `IN` (picked up and moving), `CC`, `CP`, `EA` (customs), `HP` (ready for pickup at a FedEx location), `US`, `AE`, `AO`, `DY` (delivery day updated) | `in_transit` |
| `OD` | `out_for_delivery` |
| `DL` | `delivered` |
| `RS` (returning to the shipper) | `returned` |
| `DE`, `DD`, `SE` (delivery or shipment exception, delay), `CD` (customs delay), `CA` (cancelled by the sender) | `exception` |
| Any other code, and any FedEx adds later | `unknown` |

The codes are FedEx's "Tracking Event Codes for Basic Integrated Visibility API" and "Status Code and Statuses for
Webhook Tracking Events" (`RS`), in the API reference above.

- **Events**: `scanEvents`, newest first by their time. Each time (`date`, the scan's local time with its offset) is
  written in the site's time zone. Its place is the city, state and country of `scanLocation`; its words are
  `eventDescription`, then the `exceptionDescription` of an exception.
- **Estimated delivery**: the day of `dateAndTimes` of type `ESTIMATED_DELIVERY`, else the day `estimatedDeliveryTimeWindow`
  ends. Only the day, as FedEx wrote it: FedEx gives a day as midnight at the destination, which another time zone would
  move to the day before.
- **Status text**: `latestStatusDetail.description`, then the reason of an exception or delay
  (`ancillaryDetails.reasonDescription`).
- **Link**: the carrier's public page ([Which carrier](index.md#which-carrier)).

## Failures

A call times out after 10 seconds. An answer of 429, 502, 503 or 504 is asked again, a POST too (a login and a track
call change nothing at FedEx), through the shared `HttpSession`
([Outside data](../../../template/hub/conventions/outside-data.md)); the table reads the last answer. FedEx's error is
`{"transactionId", "errors": [{"code", "message"}]}`. The answer's message names FedEx's code, never a key or the body.

| FedEx answer | `failure.code` |
| --- | --- |
| A login answered 401 (`NOT.AUTHORIZED.ERROR`: the keys are wrong, or are for the other Environment) | `refused_key` |
| A track call answered 401 after a new token, or 403 (`FORBIDDEN.ERROR`: the project has no Track API) | `refused_key` |
| A login answered 403 (too many logins from this address) or 429, a track call answered 429 | `rate_limited` |
| HTTP 500 and up, a timeout, no network | `unavailable` |
| A result with an `error` (`TRACKING.TRACKINGNUMBER.NOTFOUND` and the like), or any other refusal of a track call (`NOT.FOUND.ERROR`) | `not_found` |
| An answer that is not a token, or not a track result | `bad_answer` |

## Tests

`__tests__/test_fedex.py` runs a fake FedEx server on the test machine, which answers with FedEx's own examples
(`__tests__/samples/`, each with its source in that folder's `README.md`). No test calls FedEx, and no key is real.
