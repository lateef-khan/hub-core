use serde::Deserialize;

/// A voicemail box the call reached.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct IvrVoicemail {
    pub voicemail_box_id: Option<String>,
    /// `SUCCESS` when the box took a message, `FAILED` when it did not.
    pub voicemail_status: Option<String>,
}
