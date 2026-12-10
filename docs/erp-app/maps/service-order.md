# The order, and when a service fails

`geolocation/registry.py` `ask_in_order` is the one place that picks a service, for suggestions and for geocoding. It
asks the first row that does the job. When that service does not answer (HTTP 402 or 429, which mean no credit or too
many calls; a refused key; a server error; a timeout; no network; an answer that is not JSON or not in the shape the
service's docs give), it asks the next row with the same text.

Each service has a circuit breaker ([pybreaker](https://github.com/danielfm/pybreaker), `geolocation/outages.py`), so a
service that is down is passed over for 10 minutes and a person typing does not wait for it on every key:

- It opens after 3 calls in a row that got no answer (a timeout, no network, a server error), or at once when the service
  itself says no (out of credit, too many calls, a refused key). One call that fails now and then opens nothing.
- Its state is in the cache Redis, so every web and worker process shares it, and a long job sees it close on time.
- After 10 minutes one call is let through. An answer closes the breaker; no answer opens it for 10 more minutes.

When a breaker opens, Hub Core writes one framework **Integration Request** (a log of a call to another
system), and the same line goes to `hub_erp.geolocation.log` at the ERROR level, which a production site keeps. Hub Core
sends no alert of its own and makes no Notification: the admins make the rule in the Notification list, and it fires on
that new Integration Request. It is written by a job queued at once, so the rollback of a failed job or request does not
drop it. One comes per outage, and the next only after the service has answered once more, or a day later if it never
does. A row whose service does only one job is passed over for the other.

The Integration Request holds what a message needs:

| Field | Holds | Example |
| --- | --- | --- |
| Integration Request Service (`integration_request_service`) | The service that went down | `Geoapify` |
| Description (`request_description`) | Why it did not answer | `Geoapify is out of credit.` |
| Data (`data`) | The service asked next, its name only; empty when none is left | `LocationIQ` |
| Error (`error`) | The service's answer | `Geoapify answered HTTP 503` |
| Status | Always `Failed` | |
| Reference Document Type and Name | Always Geolocation Settings, which marks it as an address service outage | |

**Set up the alert (once, in Desk).** Go to Setup > Notification > New:

1. Document Type: `Integration Request`. Send Alert On: `New`.
2. Condition Type: `Python`. Condition: `doc.reference_doctype == "Geolocation Settings"`. (Without it the rule also fires for each call of a partner send,
   which is an Integration Request too.)
3. Channel: `System Notification` (the bell), `Email`, or both. Under Recipients, add Receiver By Role `System Manager`, or
   the people you choose.
4. Subject: `{{ doc.request_description }}`
5. Message:

```
{{ doc.request_description }}
{% if doc.data %}{{ doc.data }} is in use.{% else %}No other address service is left, so address boxes are plain text boxes for now.{% endif %}
{{ doc.error }}
```

Until the rule exists nobody is told; the ERROR log line is still written. Hub Core makes no such Notification, so its text,
recipients and channel are the site's to set and change.

Geolocation Settings refuses to save a row whose service needs an API key (Geoapify, LocationIQ, HERE) and has none: it
could never answer, so it is no fallback (`geolocation/settings_check.py`).

When every service fails, an address box is a plain text box, and nothing blocks a save or an order. An Address whose
point could not be made is tried again (see below).
