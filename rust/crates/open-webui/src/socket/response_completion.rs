use serde::Deserialize;
use serde_with::{DefaultOnError, serde_as};

use super::OutputItem;

/// A Responses API stream event. Only the start of an output item is read.
#[serde_as]
#[derive(Debug, Clone, PartialEq, Deserialize)]
#[serde(tag = "type")]
pub(crate) enum ResponseCompletion {
    #[serde(rename = "response.output_item.added")]
    OutputItemAdded {
        #[serde_as(as = "DefaultOnError")]
        #[serde(default)]
        item: OutputItem,
    },
    #[serde(other)]
    Other,
}
