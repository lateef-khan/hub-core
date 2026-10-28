use serde::Deserialize;
use serde_json::Value;
use serde_with::{DefaultOnError, VecSkipError, serde_as};

use super::{ModelError, OutputItem};
use crate::chats::ChatMessage;

/// The reply message of a saved chat. Open WebUI writes the whole answer into it when the model
/// is done: `done: true`, the text and the output items in the Responses API shape.
///
/// Every field falls back to empty when its value is odd, and an odd output item is skipped:
/// one part this SDK cannot read must not hide the `done: true` the wait ends on.
#[serde_as]
#[derive(Debug, Clone, PartialEq, Default, Deserialize)]
pub(crate) struct Reply {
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

impl Reply {
    /// The reply as the saved chat holds it. A message that cannot be read at all reads as not done.
    pub(crate) fn of(message: &ChatMessage) -> Self {
        let mut fields = message.extra.clone();
        fields.insert("done".into(), message.done.into());
        fields.insert("content".into(), message.content.clone().into());
        serde_json::from_value(Value::Object(fields)).unwrap_or_default()
    }

    pub(crate) fn is_done(&self) -> bool {
        self.done == Some(true)
    }

    pub(crate) fn output(&self) -> &[OutputItem] {
        self.output.as_deref().unwrap_or_default()
    }
}
