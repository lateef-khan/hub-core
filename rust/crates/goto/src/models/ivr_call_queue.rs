use serde::Deserialize;

/// A call queue the call went through.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct IvrCallQueue {
    pub queue_id: Option<String>,
    pub queue_name: Option<String>,
    /// Such as `ANSWERED`, or `ABANDON` when the caller hung up in the queue. Only reports
    /// have it.
    pub left_queue_reason: Option<String>,
    /// How long the caller waited in the queue, in milliseconds. Only reports have it.
    pub caller_wait_duration: Option<u64>,
}
