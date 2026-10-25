use chrono::{DateTime, Utc};
use serde::Deserialize;

use super::{CallParticipant, IvrSystem};

/// A call at one moment: the state a call event carries, and each of a report's `callStates`.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct CallState {
    pub id: Option<String>,
    pub sequence_number: Option<u64>,
    /// `STARTING`, `ACTIVE` or `ENDING`.
    #[serde(rename = "type")]
    pub kind: String,
    pub timestamp: Option<DateTime<Utc>>,
    /// Everyone in the call now. A ring group rings several lines at once.
    #[serde(default)]
    pub participants: Vec<CallParticipant>,
    #[serde(default)]
    pub interactive_voice_response_systems: Vec<IvrSystem>,
}
