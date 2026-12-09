use serde::Deserialize;

/// The tool of a `ToolCallStarted` event.
#[derive(Debug, Deserialize)]
pub(crate) struct ToolCall {
    pub(crate) tool_call_id: Option<String>,
    pub(crate) tool_name: Option<String>,
}
