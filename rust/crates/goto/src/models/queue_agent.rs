use serde::Deserialize;

/// The agent who took a queue visit.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct QueueAgent {
    /// Such as `Avery Stone (on Avery Stone)`: the agent, and the line the call rang on.
    pub name: Option<String>,
}
