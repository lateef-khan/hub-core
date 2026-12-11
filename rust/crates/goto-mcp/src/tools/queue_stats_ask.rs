use schemars::JsonSchema;
use serde::Deserialize;

use super::QueueGroupBy;

/// What `queue_stats` counts.
#[derive(Debug, Clone, Deserialize, JsonSchema)]
pub struct QueueStatsAsk {
    /// The first day, such as `2026-09-01`, in the company's time zone.
    pub from: String,
    /// The last day, included. At most 92 days in total, both days included.
    pub to: String,
    #[serde(default)]
    pub group_by: QueueGroupBy,
    /// Only this queue, by its name from `phone_directory`.
    pub queue: Option<String>,
    /// Leave empty on the first call. Pass `next_cursor` from the last answer to continue, with
    /// the same `from`, `to`, `group_by` and `queue`.
    pub cursor: Option<String>,
}
