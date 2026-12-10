use schemars::JsonSchema;
use serde::Serialize;

use super::{QueueCallerCounts, QueueCallerRow, QueuedCaller};

/// The numbers of `queue_callers`.
#[derive(Debug, Clone, Serialize, JsonSchema)]
pub struct QueueCallersAnswer {
    /// The time zone of the days and hours, such as `America/Chicago`.
    pub time_zone: String,
    /// One per queue, day or hour, in order.
    pub rows: Vec<QueueCallerRow>,
    /// Every row together.
    pub totals: QueueCallerCounts,
    /// The callers, newest first, when asked for.
    pub callers: Vec<QueuedCaller>,
    /// How many callers fit the ask in the whole range.
    pub matching_callers: u32,
    /// Give this as `cursor` for the next callers; empty on the last.
    pub next_cursor: Option<String>,
    /// What the numbers hold and what may be missing. Tell the person.
    pub notes: Vec<String>,
}
