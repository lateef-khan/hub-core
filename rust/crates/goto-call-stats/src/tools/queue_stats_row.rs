use schemars::JsonSchema;
use serde::Serialize;

use super::QueueCounts;

/// The counts of one queue, or of one queue on one day or hour.
#[derive(Debug, Clone, PartialEq, Serialize, JsonSchema)]
pub struct QueueStatsRow {
    pub queue: String,
    /// The day (`2026-09-30`) or hour (`14:00`) with `queue_day` or `queue_hour`.
    pub period: Option<String>,
    #[serde(flatten)]
    pub counts: QueueCounts,
}
