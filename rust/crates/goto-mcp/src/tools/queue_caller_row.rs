use schemars::JsonSchema;
use serde::Serialize;

use super::QueueCallerCounts;

/// One row of `queue_callers`.
#[derive(Debug, Clone, PartialEq, Serialize, JsonSchema)]
pub struct QueueCallerRow {
    /// The queue, the day (`2026-12-09`) or the hour (`2026-12-09 14:00`).
    pub group: String,
    #[serde(flatten)]
    pub counts: QueueCallerCounts,
}
