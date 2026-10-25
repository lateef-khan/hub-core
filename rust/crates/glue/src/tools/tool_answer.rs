use serde::Serialize;

use super::tool_result::ToolResult;

/// The `/tool` answer; the Open WebUI tool hands `result` to the model.
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct ToolAnswer {
    pub result: ToolResult,
}
