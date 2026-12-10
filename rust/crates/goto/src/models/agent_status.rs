use chrono::{DateTime, Utc};
use serde::Deserialize;
use serde_with::{DefaultOnError, serde_as};

use super::AgentSuperstate;
use crate::utils::utc_time;

/// One span an agent spent in one state, an item of GoTo's historical agent status. GoTo sends
/// it once for each queue the agent is in.
#[serde_as]
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct AgentStatus {
    pub agent_id: Option<String>,
    pub agent_name: Option<String>,
    #[serde_as(as = "DefaultOnError")]
    #[serde(default)]
    pub superstate: Option<AgentSuperstate>,
    /// Working: `TALKING` or `WRAPUP`; paused: the pause reason. Empty otherwise.
    pub substate: Option<String>,
    #[serde(default, deserialize_with = "utc_time::optional")]
    pub start_time: Option<DateTime<Utc>>,
    #[serde(default, deserialize_with = "utc_time::optional")]
    pub end_time: Option<DateTime<Utc>>,
    /// In milliseconds, though GoTo's reference says seconds. Up to now for a span not ended.
    pub duration: Option<u64>,
    pub queue_id: Option<String>,
    pub queue_name: Option<String>,
}
