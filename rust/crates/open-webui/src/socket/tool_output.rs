use serde::Deserialize;
use serde::de::IgnoredAny;
use serde_with::{VecSkipError, serde_as};

use super::ToolOutputPart;

/// A tool's result: plain text, or a list of parts such as `input_text`. An odd part is skipped.
#[serde_as]
#[derive(Debug, Clone, PartialEq, Deserialize)]
#[serde(untagged)]
pub(crate) enum ToolOutput {
    Text(String),
    Parts(#[serde_as(as = "VecSkipError<_>")] Vec<ToolOutputPart>),
    Other(IgnoredAny),
}
