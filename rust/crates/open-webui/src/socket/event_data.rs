use serde::Deserialize;
use serde::de::IgnoredAny;

use super::KnownEvent;

/// The `data` of an `events` message. Open WebUI sends many kinds with many shapes (titles,
/// tags, streamed text); a kind this SDK does not read is `Other`, whatever its shape, so it
/// cannot fail the message. serde's catch-all variant cannot take content, hence the two steps.
#[derive(Debug, Clone, PartialEq, Deserialize)]
#[serde(untagged)]
pub(crate) enum EventData {
    Known(KnownEvent),
    Other(IgnoredAny),
}
