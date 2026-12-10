use schemars::JsonSchema;
use serde::Serialize;

use super::AgentStatsRow;

/// The numbers of `agent_stats`.
#[derive(Debug, Clone, Serialize, JsonSchema)]
pub struct AgentStatsAnswer {
    pub time_zone: String,
    /// One per agent, by name.
    pub rows: Vec<AgentStatsRow>,
    /// What the numbers hold and what may be missing. Tell the person.
    pub notes: Vec<String>,
}
