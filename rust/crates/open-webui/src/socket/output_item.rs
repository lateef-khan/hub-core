use serde::Deserialize;
use serde_with::{DefaultOnError, VecSkipError, serde_as};

use super::{ContentPart, ToolOutput};

/// One output item of a Responses API answer. An odd field reads as empty and an odd content
/// part is skipped, so the item and the answer around it still read.
#[serde_as]
#[derive(Debug, Clone, PartialEq, Default, Deserialize)]
#[serde(tag = "type", rename_all = "snake_case")]
pub(crate) enum OutputItem {
    /// Text the model wrote.
    Message {
        #[serde_as(as = "DefaultOnError<VecSkipError<_>>")]
        #[serde(default)]
        content: Vec<ContentPart>,
    },
    /// The model called a tool.
    FunctionCall {
        #[serde_as(as = "DefaultOnError")]
        #[serde(default)]
        id: Option<String>,
        #[serde_as(as = "DefaultOnError")]
        #[serde(default)]
        call_id: Option<String>,
        #[serde_as(as = "DefaultOnError")]
        #[serde(default)]
        name: Option<String>,
        /// `completed` once the call is written out in full.
        #[serde_as(as = "DefaultOnError")]
        #[serde(default)]
        status: Option<String>,
    },
    /// What the tool gave back.
    FunctionCallOutput {
        #[serde_as(as = "DefaultOnError")]
        #[serde(default)]
        call_id: Option<String>,
        #[serde_as(as = "DefaultOnError")]
        #[serde(default)]
        output: Option<ToolOutput>,
        #[serde_as(as = "DefaultOnError")]
        #[serde(default)]
        status: Option<String>,
    },
    Reasoning,
    #[default]
    #[serde(other)]
    Other,
}
