use serde::Deserialize;

/// An agent's high-level state.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Deserialize)]
#[serde(rename_all = "SCREAMING_SNAKE_CASE")]
pub enum AgentSuperstate {
    Login,
    Logout,
    Available,
    Paused,
    Working,
    /// A state GoTo added later.
    #[serde(other)]
    Other,
}
