# Traces: API calls

Besides each background job run, [Traces](traces.md) records the API calls made from outside the Desk: a
company's other systems with an API key, OAuth tools, and guests (`erp-app/hub_erp/hub_erp/traces/calls.py`). A call
is one more trace in the same day file, with no new column. The Desk's own clicks are left out: they are most of the
calls a site gets.

## Which calls are kept

The framework's monitor writes a line for each request. A request line becomes a trace only when all of these hold:

1. Its path is `/api/method/<name>` or `/api/v2/method/<name>`, where `<name>` is a dotted method name of at most 128
   characters. Any other path (`/api/resource/...`, `/app/...`, `/login`) can hold a document's name, and a User's
   name is an email address, so it is never kept.
2. Its answer is not a 404, a probe of a method that does not exist, and it is not a call of
   `hub_erp.traces.receive`: each batch of the stack's own programs' spans would be one more trace
   ([Traces: the stack's own programs](traces-outside.md)).
3. One of these:
   - the caller did not sign in with a Desk session: it used an API key, an OAuth bearer token, basic auth, or no
     sign-in (a guest);
   - the call recorded an item with `record_item` ([Recording items](traces.md#recording-items));
   - an app lists the method in its `hooks.py`, by its full name or a prefix:

```python
hub_erp_recorded_methods = ["acme_custom.api."]
```

How the caller signed in comes from a `before_request` hook (`calls.note_auth`). It reads only the scheme of the
`Authorization` header (`token`, `bearer`, `basic`) and whether a `sid` cookie other than the guest's is sent, never
their values. It runs before the framework checks them, so it is the kind the caller claims. It adds one key to the
line of an API method call: `hub_core_auth`, one of `token`, `bearer`, `basic`, `session` or `guest`.

## What is never stored

- **The IP address.** The request line holds it, so the line's model has no field for it, and it is dropped on parse.
  The closed monitor files keep the raw lines at most 7 days ([Shipping traces](traces-shipping.md)).
- **The query string.** The framework keeps the path only.
- **The user.** A user's id is an email address. Only how the caller signed in is kept.
- **The request and answer bodies,** the user agent and the rate limiter's counters.

## A call as a span

A call is OpenTelemetry's HTTP server span:

| Field | Value |
| --- | --- |
| name | `{method} {route}`, such as `POST /api/method/acme_custom.api.orders` |
| kind | SERVER (2). A job run is CONSUMER (5); a file written before calls were kept has INTERNAL (1) |
| status | ERROR on a 5xx answer or when the framework recorded an error class; else unset. A 4xx is a refusal, not a failure |
| `code.function.name` | The method called. The page's operation, as a job's method is |
| `http.request.method`, `http.route`, `http.response.status_code`, `http.response.body.size` | From the line |
| `error.type` | The error's class, or the status code as text for a 5xx with none |
| `hub_core.site`, `hub_core.request.auth` | The site, and how the caller signed in |
| `hub_core.request_id` | The framework's id of the request, the `trace_id` of its Error Log |

The items a call records are its child spans, as for a job run.

A caller can choose the request's id: the framework takes its `X-Frappe-Request-Id` header. So a call's trace id is
not that id: it is the first 32 hex digits of the SHA-256 of `request:<id>:<time>`, and its span ids come from the
same text. A call can never take a job run's ids, nor replace its row when the day files merge. The id itself is kept
only as `hub_core.request_id`, when it has the framework's form (8 to 64 hex digits and dashes).
