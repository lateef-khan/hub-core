use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

/// How `queue_stats` splits its counts into rows. Days and hours are by when the call started,
/// in the company's time zone.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum QueueGroupBy {
    #[default]
    Queue,
    QueueDay,
    /// Each queue's hours 00:00 to 23:00, every day of the range added together.
    QueueHour,
}
