use serde::Deserialize;

use super::{IvrCallQueue, IvrVoicemail};

/// What an interactive voice response system is, by the `value` GoTo gives it.
#[derive(Debug, Clone, PartialEq, Eq, Default, Deserialize)]
#[serde(tag = "value", rename_all = "SCREAMING_SNAKE_CASE")]
pub enum IvrSystemType {
    CallQueue(IvrCallQueue),
    Voicemail(IvrVoicemail),
    /// A dial plan, or a kind this SDK does not read.
    #[default]
    #[serde(other)]
    Other,
}
