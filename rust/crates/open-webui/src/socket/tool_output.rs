use serde::Deserialize;
use serde::de::IgnoredAny;

use super::ToolOutputPart;

/// A tool's result: plain text, or a list of parts such as `input_text`.
#[derive(Debug, Clone, PartialEq, Deserialize)]
#[serde(untagged)]
pub(crate) enum ToolOutput {
    Text(String),
    Parts(Vec<ToolOutputPart>),
    Other(IgnoredAny),
}
