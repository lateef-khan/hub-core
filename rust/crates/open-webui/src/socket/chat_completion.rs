use serde::Deserialize;
use serde_with::{DefaultOnError, VecSkipError, serde_as};

use super::{ModelError, OutputItem};

/// The `chat:completion` data. While the model writes it carries the text so far; the last one
/// has `done: true` and the whole answer.
///
/// Every field falls back to empty when its value is odd, and an odd output item is skipped:
/// one part this SDK cannot read must not hide the `done: true` the wait ends on.
#[serde_as]
#[derive(Debug, Clone, PartialEq, Default, Deserialize)]
pub(crate) struct ChatCompletion {
    #[serde_as(as = "DefaultOnError")]
    #[serde(default)]
    pub done: Option<bool>,
    #[serde_as(as = "DefaultOnError")]
    #[serde(default)]
    pub content: Option<String>,
    /// The model's output items, in the Responses API shape.
    #[serde_as(as = "DefaultOnError<Option<VecSkipError<_>>>")]
    #[serde(default)]
    pub output: Option<Vec<OutputItem>>,
    #[serde_as(as = "DefaultOnError")]
    #[serde(default)]
    pub error: Option<ModelError>,
}

impl ChatCompletion {
    pub(crate) fn is_done(&self) -> bool {
        self.done == Some(true)
    }

    pub(crate) fn output(&self) -> &[OutputItem] {
        self.output.as_deref().unwrap_or_default()
    }
}
