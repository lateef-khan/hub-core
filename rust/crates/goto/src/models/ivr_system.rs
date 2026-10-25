use serde::Deserialize;
use serde_with::{DefaultOnError, serde_as};

use super::IvrSystemType;

/// One of a call's `interactiveVoiceResponseSystems`: a dial plan, queue or voicemail box.
#[serde_as]
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct IvrSystem {
    pub id: Option<String>,
    /// A type this SDK cannot read is [`IvrSystemType::Other`].
    #[serde_as(as = "DefaultOnError")]
    #[serde(rename = "type", default)]
    pub kind: IvrSystemType,
}
