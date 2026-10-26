use serde::Serialize;

/// The answer to a tool: `{ result }`, the text the model reads.
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct ToolAnswer {
    pub result: String,
}
