use chrono::{DateTime, Utc};
use serde::Deserialize;
use serde_with::{DefaultOnNull, VecSkipError, serde_as};

use super::{CallParticipant, IvrSystem};

/// A call at one moment: the state a call event carries, and each of a report's `callStates`.
#[serde_as]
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
    #[serde_as(as = "DefaultOnNull<VecSkipError<_>>")]
    #[serde(default)]
    pub participants: Vec<CallParticipant>,
    #[serde_as(as = "DefaultOnNull<VecSkipError<_>>")]
    #[serde(default)]
    pub interactive_voice_response_systems: Vec<IvrSystem>,
}
