use serde_json::Value;

use crate::utils::json::{items, text};

/// One call in GoTo's call list.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ReportSummary {
    /// The `conversationSpaceId`.
    pub id: String,
    /// Whether the call can be worth a note: inbound, it reached a staff phone; outbound, it
    /// dialed an outside number. Only these are worth reading in full.
    pub may_be_logged: bool,
}

impl ReportSummary {
    /// Reads one item of the report-summaries list. `None` when it has no call id.
    pub fn read(summary: &Value) -> Option<Self> {
        let id = text(summary, &["conversationSpaceId"])?;
        let mut participants = items(summary, "participants").peekable();

        // Inbound, the participants are the staff phones the call reached; outbound, the
        // parties dialed.
        let may_be_logged = if text(summary, &["direction"]) == Some("OUTBOUND") {
            participants.any(|party| text(party, &["type", "value"]) == Some("PHONE_NUMBER"))
        } else {
            participants.peek().is_some()
        };

        Some(Self {
            id: id.to_owned(),
            may_be_logged,
        })
    }
}
