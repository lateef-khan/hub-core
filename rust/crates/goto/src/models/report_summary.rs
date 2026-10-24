use serde_json::Value;

use crate::utils::json::text;

/// One call in GoTo's call list.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ReportSummary {
    /// The `conversationSpaceId`.
    pub id: String,
}

impl ReportSummary {
    /// Reads one item of the report-summaries list. `None` when it has no call id.
    pub fn read(summary: &Value) -> Option<Self> {
        let id = text(summary, &["conversationSpaceId"])?;
        Some(Self { id: id.to_owned() })
    }
}
