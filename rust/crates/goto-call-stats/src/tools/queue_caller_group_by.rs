use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

/// How `queue_callers` splits its numbers into rows, by when the caller entered the queue, in the
/// company's time zone.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum QueueCallerGroupBy {
    /// One row per queue, as GoTo's board grouped by queue.
    #[default]
    Queue,
    /// One row per day, every queue together.
    Day,
    /// One row per hour of each day, every queue together, as GoTo's board grouped by date.
    Hour,
}
