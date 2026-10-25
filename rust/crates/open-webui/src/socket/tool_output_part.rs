use serde::Deserialize;
use serde_with::{DefaultOnError, serde_as};

/// One part of a tool's result; only its text is read.
#[serde_as]
#[derive(Debug, Clone, PartialEq, Deserialize)]
pub(crate) struct ToolOutputPart {
    #[serde_as(as = "DefaultOnError")]
    #[serde(default)]
    pub text: Option<String>,
}
