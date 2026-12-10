use schemars::JsonSchema;
use serde::Serialize;

/// The numbers of one row of GoTo's Queue caller board. Seconds are whole, as GoTo gives them; an
/// average is rounded to the nearest second, as the board does. `calls = handled + abandoned +
/// outflowed_customer + outflowed_system + outflowed_user + pending_callbacks + other`.
#[derive(Debug, Clone, Default, PartialEq, Serialize, JsonSchema)]
pub struct QueueCallerCounts {
    /// Callers that entered a queue. A caller who went through two queues counts in each.
    pub calls: u32,
    /// Callers an agent answered.
    pub handled: u32,
    pub handled_percent: Option<f64>,
    /// Callers who hung up while waiting.
    pub abandoned: u32,
    pub abandoned_percent: Option<f64>,
    /// Callers who left by a key press.
    pub outflowed_customer: u32,
    /// Callers the queue sent on: its time limit, a full queue, or no agents logged in.
    pub outflowed_system: u32,
    /// Callers a supervisor picked up, moved or removed.
    pub outflowed_user: u32,
    /// Callers waiting for the callback they asked for.
    pub pending_callbacks: u32,
    /// Callers with an outcome GoTo gave no group above.
    pub other: u32,
    /// Abandoned callers GoTo sent a text message to.
    pub abandon_sms_sent: u32,
    pub talk_seconds_total: u64,
    /// Per handled caller.
    pub talk_seconds_avg: Option<u32>,
    /// The wait of handled callers in the queue.
    pub speed_of_answer_seconds_avg: Option<u32>,
    pub wait_for_answer_seconds_max: Option<u32>,
    /// The wait of abandoned callers before they hung up.
    pub time_to_abandon_seconds_avg: Option<u32>,
    pub wait_before_abandon_seconds_max: Option<u32>,
    /// The wait of every caller, but those who found the queue with no agents.
    pub wait_seconds_avg: Option<u32>,
    /// How long the answering agent's phone rang.
    pub agent_ring_seconds_avg: Option<u32>,
    /// The whole call of a handled caller.
    pub call_seconds_avg: Option<u32>,
    /// Handled callers answered within the queue's service level, of those it applies to.
    pub service_level_met_percent: Option<f64>,
}
