use serde::Deserialize;

use super::IvrSystemType;

/// One of a call's `interactiveVoiceResponseSystems`: a dial plan, queue or voicemail box.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct IvrSystem {
    pub id: Option<String>,
    #[serde(rename = "type", default)]
    pub kind: IvrSystemType,
}
