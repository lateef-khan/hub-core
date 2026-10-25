use serde::Deserialize;
use serde_with::{DefaultOnError, serde_as};

use super::{ParticipantStatus, ParticipantType};

/// One participant of a call, as call events, call reports and the call list give it.
/// A status or type GoTo sends without a `value`, or in a form this SDK cannot read, reads as
/// `None` or [`ParticipantType::Other`], so it does not fail the whole call state or report.
#[serde_as]
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct CallParticipant {
    /// The participant's id in this call; a report's call states name participants by it.
    pub id: Option<String>,
    /// Set in a call state; the participant lists of a report and of the call list have none.
    #[serde_as(as = "DefaultOnError")]
    #[serde(default)]
    pub status: Option<ParticipantStatus>,
    #[serde_as(as = "DefaultOnError")]
    #[serde(rename = "type", default)]
    pub kind: ParticipantType,
}
