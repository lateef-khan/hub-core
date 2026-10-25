use serde::{Deserialize, Serialize};
use serde_json::{Map, Value};
use serde_with::{DefaultOnError, serde_as};

/// The dashboard settings a user keeps. The typed fields are Chatwoot's audio alert settings;
/// a field left `None` is not sent. A typed field of another kind (older Chatwoot kept
/// `enable_audio_alerts` as `true` or `false`) reads as `None`, so one odd setting does not stop
/// the whole profile from loading.
#[serde_as]
#[derive(Debug, Clone, Default, PartialEq, Serialize, Deserialize)]
pub struct UiSettings {
    /// The kinds of conversation that play a sound, joined by `+` (`none` for no sound).
    #[serde_as(as = "DefaultOnError")]
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub enable_audio_alerts: Option<String>,
    #[serde_as(as = "DefaultOnError")]
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub always_play_audio_alert: Option<bool>,
    #[serde_as(as = "DefaultOnError")]
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub alert_if_unread_assigned_conversation_exist: Option<bool>,
    #[serde_as(as = "DefaultOnError")]
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub notification_tone: Option<String>,
    /// Every other setting. Chatwoot replaces the whole map on a change, so the settings this
    /// SDK does not know must go back as they came.
    #[serde(flatten)]
    pub extra: Map<String, Value>,
}
