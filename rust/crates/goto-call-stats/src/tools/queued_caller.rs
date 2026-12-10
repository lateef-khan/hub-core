use schemars::JsonSchema;
use serde::Serialize;

/// One caller's visit to one queue.
#[derive(Debug, Clone, PartialEq, Serialize, JsonSchema)]
pub struct QueuedCaller {
    /// GoTo's id of the call, as `list_calls` shows it.
    pub call_id: Option<String>,
    /// When the caller entered the queue, in the company's time zone.
    pub started: String,
    pub queue: String,
    /// GoTo's outcome, such as `handled`, `abandoned` or `outflowed_system`.
    pub outcome: String,
    /// GoTo's reason the caller left the queue, such as `ANSWERED`, `ABANDON` or `TIMEOUT`.
    pub left_queue_reason: Option<String>,
    /// The agent who took the call.
    pub agent: Option<String>,
    pub wait_seconds: Option<u64>,
    pub agent_ring_seconds: Option<u64>,
    pub talk_seconds: Option<u64>,
    pub call_seconds: Option<u64>,
    /// Whether it was answered within the queue's service level; empty when that does not apply.
    pub service_level_met: Option<bool>,
    /// The company number the caller dialed, by its name.
    pub company_line: Option<String>,
    pub callback_requested: Option<bool>,
    /// Only the last 4 digits of the caller, such as `•••0142`, or `hidden`.
    pub caller_number_masked: String,
}
