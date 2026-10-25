use super::{CallDirection, ParticipantType, ReportSummaryItem};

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
    /// `None` when the item has no call id.
    pub(crate) fn from_item(item: ReportSummaryItem) -> Option<Self> {
        // Inbound, the participants are the staff phones the call reached; outbound, the
        // parties dialed.
        let may_be_logged = if item.direction == Some(CallDirection::Outbound) {
            item.participants
                .iter()
                .any(|party| matches!(party.kind, ParticipantType::PhoneNumber(_)))
        } else {
            !item.participants.is_empty()
        };
        Some(Self {
            id: item.conversation_space_id?,
            may_be_logged,
        })
    }
}
