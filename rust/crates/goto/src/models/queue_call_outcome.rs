use serde::Deserialize;

/// How a queue visit ended, GoTo's `callOutcome`.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "SCREAMING_SNAKE_CASE")]
pub enum QueueCallOutcome {
    Handled,
    Abandoned,
    CallbackPending,
    Outflowed,
    /// The caller left by a key press.
    OutflowedCustomer,
    /// A time limit, a full queue, or a queue with no agents.
    OutflowedSystem,
    /// A supervisor picked up, moved or removed the call.
    OutflowedUser,
    Timedout,
    /// GoTo's spelling.
    Transfered,
    /// An outcome GoTo added later.
    #[serde(other)]
    Other,
}
