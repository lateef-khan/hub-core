use serde::Deserialize;

use super::{ContentPart, ToolOutput};

/// One output item of a Responses API answer.
#[derive(Debug, Clone, PartialEq, Deserialize)]
#[serde(tag = "type", rename_all = "snake_case")]
pub(crate) enum OutputItem {
    /// Text the model wrote.
    Message {
        #[serde(default)]
        content: Vec<ContentPart>,
    },
    /// The model called a tool.
    FunctionCall {
        id: Option<String>,
        call_id: Option<String>,
        name: Option<String>,
    },
    /// What the tool gave back.
    FunctionCallOutput {
        output: Option<ToolOutput>,
    },
    Reasoning,
    #[serde(other)]
    Other,
}
