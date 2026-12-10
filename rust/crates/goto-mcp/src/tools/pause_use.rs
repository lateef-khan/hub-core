use schemars::JsonSchema;
use serde::Serialize;

/// How an agent used one pause reason.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, JsonSchema)]
pub struct PauseUse {
    /// Such as `Break` or `Meal`.
    pub reason: String,
    pub count: u32,
    pub seconds: u64,
}
