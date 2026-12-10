use schemars::JsonSchema;
use serde::Deserialize;

/// What `agent_stats` reads.
#[derive(Debug, Clone, Deserialize, JsonSchema)]
pub struct AgentStatsAsk {
    /// The first day, such as `2026-12-01`, in the company's time zone.
    pub from: String,
    /// The last day, included. At most 14 days in total, both days included.
    pub to: String,
    /// Only this agent, by name.
    pub agent: Option<String>,
}
