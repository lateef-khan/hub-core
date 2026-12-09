# Geocoding (`geolocation/geocoding/`)

Each Address gets a **Map** section: `latitude` and `longitude` (named so that the framework's Map view shows Addresses) and
**Point**:

- **Found**: a service placed the text.
- **Not found**: the service found no match, and the point is 0, 0 (a Float field cannot be empty; every map treats 0, 0
  as no point). Correct the text, or type the point and pick "Set by hand".
- **Set by hand**: the point is kept when the text changes.

A save whose postal text changed (`address_line1` to `country`) puts the Address in a merged job
([Merged jobs](../merged-jobs.md)), so a burst of saves makes no burst of jobs. A call to a service that times out, finds no
network or gets a server error is made once more 2 seconds later. When no service answers, the merged job tries the
Address again 1, 5 and 30 minutes later, then it goes to the Error Log. While every service's breaker is open, no service
is asked: the Address is left as it is, spends none of its tries, and waits until the first breaker lets a call through.
So one failure in the middle of **Geocode all addresses** leaves only that Address for later, and an outage leaves the
rest waiting, not failed. A daily job (`retry_missing_points`) asks again for each Address whose point is not made for its
text yet; one the service could not place is not asked again for the same text.

The **Geocode all addresses** button asks for every Address that has no point for its text yet: for a site that turns
geocoding on with Addresses already saved, or that changed its services. It runs in the background
(`frappe.enqueue` with a fixed job id, so a second press while it runs adds nothing).

`geolocation/geocoding/lookup.py` `geocode_text(text)` gives the point of a typed address or postal code, kept in the
cache for 30 days (a text with no match for 1 day).
