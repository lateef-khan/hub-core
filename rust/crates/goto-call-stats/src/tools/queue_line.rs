use schemars::JsonSchema;
use serde::Serialize;

/// A call queue.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, JsonSchema)]
pub struct QueueLine {
    pub name: String,
    /// Such as `1101`, when it has one.
    pub extension: Option<String>,
}
