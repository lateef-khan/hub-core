use schemars::JsonSchema;
use serde::Serialize;

use super::QueueStatsRow;

/// The counts of `queue_stats`.
#[derive(Debug, Clone, Serialize, JsonSchema)]
pub struct QueueStatsAnswer {
    /// The time zone of the days and hours, such as `America/Chicago`.
    pub time_zone: String,
    /// One per queue (and day or hour), in order. When `complete` is false, only the calls this
    /// part counted.
    pub rows: Vec<QueueStatsRow>,
    /// False when this answer counts only part of the calls: call `queue_stats` again with
    /// `next_cursor` and add the parts together.
    pub complete: bool,
    /// Give this as `cursor` to count the next part; empty when `complete` is true.
    pub next_cursor: Option<String>,
    /// What the numbers hold and what may be missing. Tell the person.
    pub notes: Vec<String>,
}
