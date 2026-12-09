use schemars::JsonSchema;
use serde::Serialize;

use super::QueueStatsRow;

/// The counts of `queue_stats`.
#[derive(Debug, Clone, Serialize, JsonSchema)]
pub struct QueueStatsAnswer {
    /// The time zone of the days and hours, such as `America/Chicago`.
    pub time_zone: String,
    /// One per queue (and day or hour), in order.
    pub rows: Vec<QueueStatsRow>,
    /// What the numbers hold and what may be missing. Tell the person.
    pub notes: Vec<String>,
}
