# The answer

What [`track`](index.md) gives, the same for every carrier and provider.

`track(tracking_number, carrier=None)` (GET) gives one shape for every carrier
(`types/tracking.py`):

| Field | Is |
| --- | --- |
| `tracking_number` | The number as read: spaces out, letters capital |
| `carrier`, `carrier_name` | The carrier's key and name (`ups`, `UPS`); none when no carrier was found |
| `status` | One of `pre_transit` (label made), `in_transit`, `out_for_delivery`, `delivered`, `exception`, `returned` (on its way back to the sender), `unknown` |
| `status_text` | The provider's own words for the status |
| `estimated_delivery` | A day, or a time |
| `last_update` | The newest event: `time`, `place` (city, state, country), `description` |
| `events` | Every event, newest first, each as `last_update` |
| `link` | The carrier's public tracking page |
| `provider` | The provider that was asked; none for a link-only answer |
| `failure` | When the provider could not answer: `code` (`not_found`, `unavailable`, `refused_key`, `not_set_up` (the account cannot track this carrier), `rate_limited`, `bad_answer`) and `message`, a sentence for a person with no key, address or request in it. The status is then `unknown`, and the link is still given |
| `checked_at` | When the provider was asked for this answer; none for a link-only answer |

Times are in the site's time zone (`YYYY-MM-DD HH:MM:SS`). A text that is not a tracking number (empty, more than
140 characters, or a character that is not a letter, a digit or `-`) is refused with a message, before any call.
