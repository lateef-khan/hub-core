use schemars::JsonSchema;
use serde::Serialize;

/// The counts of one queue row. `offered = answered + abandoned + other_left`.
#[derive(Debug, Clone, Default, PartialEq, Serialize, JsonSchema)]
pub struct QueueCounts {
    /// Calls that entered the queue. A call that went through two queues counts in each.
    pub offered: u32,
    /// Calls the queue gave to a staff line that answered.
    pub answered: u32,
    /// Calls where the caller hung up while waiting.
    pub abandoned: u32,
    /// Calls that left the queue another way: a time limit, a key press, or a reason GoTo did
    /// not give.
    pub other_left: u32,
    /// `answered / offered`, from 0 to 1.
    pub answer_rate: Option<f64>,
    /// How long callers waited in the queue, over the calls GoTo gave a wait for.
    pub wait_seconds_avg: Option<f64>,
    pub wait_seconds_max: Option<f64>,
}
