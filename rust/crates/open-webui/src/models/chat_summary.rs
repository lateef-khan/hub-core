use serde::Deserialize;

/// One row of the chat list.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct ChatSummary {
    pub id: String,
    pub title: String,
    /// Seconds since the epoch.
    pub updated_at: u64,
}
