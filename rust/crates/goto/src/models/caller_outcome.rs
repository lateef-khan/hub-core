use serde::Deserialize;

/// How a call ended for its caller, as the report summaries list gives it.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "SCREAMING_SNAKE_CASE")]
pub enum CallerOutcome {
    Normal,
    Missed,
    Voicemail,
    LeftQueue,
    LeftParkingSpot,
    LeftOnHold,
    LeftDialPlan,
    /// The call had more than 250 events.
    Truncated,
    /// GoTo does not know, also for calls from before the field existed.
    Unknown,
    /// An outcome GoTo added after this SDK was written.
    #[serde(other)]
    Other,
}

impl CallerOutcome {
    /// The value GoTo takes in `conversationCallerOutcome`; `None` for one it never sends.
    pub fn as_wire(self) -> Option<&'static str> {
        Some(match self {
            Self::Normal => "NORMAL",
            Self::Missed => "MISSED",
            Self::Voicemail => "VOICEMAIL",
            Self::LeftQueue => "LEFT_QUEUE",
            Self::LeftParkingSpot => "LEFT_PARKING_SPOT",
            Self::LeftOnHold => "LEFT_ON_HOLD",
            Self::LeftDialPlan => "LEFT_DIAL_PLAN",
            Self::Truncated => "TRUNCATED",
            Self::Unknown => "UNKNOWN",
            Self::Other => return None,
        })
    }
}
