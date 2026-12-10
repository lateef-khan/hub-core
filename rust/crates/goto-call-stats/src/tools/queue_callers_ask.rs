use schemars::JsonSchema;
use serde::Deserialize;

use super::QueueCallerGroupBy;

/// What `queue_callers` reads.
#[derive(Debug, Clone, Deserialize, JsonSchema)]
pub struct QueueCallersAsk {
    /// The first day, such as `2026-12-01`, in the company's time zone.
    pub from: String,
    /// The last day, included. At most 92 days in total, both days included.
    pub to: String,
    #[serde(default)]
    pub group_by: QueueCallerGroupBy,
    /// Only this queue, by its name.
    pub queue: Option<String>,
    /// Only the callers this agent took, by the name `agent_stats` shows.
    pub agent: Option<String>,
    /// Also list each caller, newest first.
    #[serde(default)]
    pub list_callers: bool,
    /// How many callers to list, 1 to 200; 50 when left out.
    pub limit: Option<u32>,
    /// The `next_cursor` of the last answer, for the next callers.
    pub cursor: Option<String>,
}
