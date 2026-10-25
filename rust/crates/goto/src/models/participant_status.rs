use serde::Deserialize;

/// Where a participant is in a call.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct ParticipantStatus {
    /// Such as `RINGING`, `CONNECTED` or `DISCONNECTING`.
    pub value: String,
}
