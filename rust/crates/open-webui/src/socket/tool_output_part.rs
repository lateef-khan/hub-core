use serde::Deserialize;

/// One part of a tool's result; only its text is read.
#[derive(Debug, Clone, PartialEq, Deserialize)]
pub(crate) struct ToolOutputPart {
    pub text: Option<String>,
}
