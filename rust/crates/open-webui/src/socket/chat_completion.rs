use serde::Deserialize;

use super::{ModelError, OutputItem};

/// The `chat:completion` data. While the model writes it carries the text so far; the last one
/// has `done: true` and the whole answer.
#[derive(Debug, Clone, PartialEq, Default, Deserialize)]
pub(crate) struct ChatCompletion {
    pub done: Option<bool>,
    pub content: Option<String>,
    /// The model's output items, in the Responses API shape.
    pub output: Option<Vec<OutputItem>>,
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
