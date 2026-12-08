use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

/// How a call ended. An inbound call is `answered` when a staff line took part in it; otherwise
/// GoTo's outcome for the caller says which kind of unanswered it was. An outbound call is
/// `connected` when the other side picked up.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum Outcome {
    /// Inbound, and a staff line took part.
    Answered,
    /// Inbound, no staff line took part, and GoTo says the caller was missed.
    Missed,
    /// Inbound, no staff line took part, and the caller reached voicemail.
    Voicemail,
    /// Inbound, no staff line took part, and the caller hung up while a queue held them.
    AbandonedInQueue,
    /// Inbound, no staff line took part, for any other reason: hung up in the menu, on hold, or
    /// an outcome GoTo does not know.
    OtherUnanswered,
    /// Outbound, and the other side picked up.
    Connected,
    /// Outbound, and the other side never picked up.
    NotConnected,
}
