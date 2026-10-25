use serde::Deserialize;

use super::OutputItem;

/// A Responses API stream event. Only the start of an output item is read.
#[derive(Debug, Clone, PartialEq, Deserialize)]
#[serde(tag = "type")]
pub(crate) enum ResponseCompletion {
    #[serde(rename = "response.output_item.added")]
    OutputItemAdded { item: OutputItem },
    #[serde(other)]
    Other,
}
