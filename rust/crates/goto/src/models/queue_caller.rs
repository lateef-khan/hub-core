use chrono::{DateTime, Utc};
use serde::Deserialize;
use serde_with::{DefaultOnError, DefaultOnNull, serde_as};

use super::{QueueAgent, QueueCallOutcome, QueueCallerParty, QueueRef, ServiceLevelMet};

/// One caller's visit to one call queue, an item of GoTo's Queue Caller Details. Times are in
/// whole seconds.
#[serde_as]
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct QueueCaller {
    pub start_time: Option<DateTime<Utc>>,
    /// The calls of this visit, by the `conversationSpaceId` the call reports use.
    #[serde_as(as = "DefaultOnNull")]
    #[serde(default)]
    pub conversation_space_ids: Vec<String>,
    #[serde_as(as = "DefaultOnError")]
    #[serde(default)]
    pub call_outcome: Option<QueueCallOutcome>,
    /// Such as `ANSWERED`, `ABANDON`, `TIMEOUT` or `JOINED_EMPTY`.
    pub left_queue_reason: Option<String>,
    /// The name of the company number the caller dialed.
    pub dialed_number_name: Option<String>,
    pub sms_sent: Option<bool>,
    pub callback_requested: Option<bool>,
    pub talk_duration: Option<u64>,
    /// The whole call.
    pub duration: Option<u64>,
    /// In the queue.
    pub wait_time: Option<u64>,
    /// How long the answering agent's phone rang.
    pub agent_ring_time: Option<u64>,
    #[serde_as(as = "DefaultOnError")]
    #[serde(default)]
    pub met_service_level: Option<ServiceLevelMet>,
    #[serde_as(as = "DefaultOnError")]
    #[serde(default)]
    pub caller: Option<QueueCallerParty>,
    #[serde_as(as = "DefaultOnError")]
    #[serde(default)]
    pub queue: Option<QueueRef>,
    #[serde_as(as = "DefaultOnError")]
    #[serde(default)]
    pub agent: Option<QueueAgent>,
}
