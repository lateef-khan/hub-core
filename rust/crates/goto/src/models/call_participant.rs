use serde::Deserialize;

use super::{ParticipantStatus, ParticipantType};

/// One participant of a call, as call events, call reports and the call list give it.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct CallParticipant {
    /// The participant's id in this call; a report's call states name participants by it.
    pub id: Option<String>,
    /// Set in a call state; the participant lists of a report and of the call list have none.
    pub status: Option<ParticipantStatus>,
    #[serde(rename = "type", default)]
    pub kind: ParticipantType,
}
