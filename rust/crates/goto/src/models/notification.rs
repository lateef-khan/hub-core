use chrono::{DateTime, Utc};
use serde::Deserialize;
use serde_with::{DefaultOnError, serde_as};

use super::NotificationContent;

/// One post GoTo sends to a webhook channel. Call events and call reports share the channel.
#[serde_as]
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct Notification {
    /// Such as `call-events` or `call-events-report`.
    pub source: Option<String>,
    /// When GoTo sent it; a report notification has none. Nothing depends on it, so a time in
    /// another form reads as `None` instead of losing the event.
    #[serde_as(as = "DefaultOnError")]
    #[serde(default)]
    pub timestamp: Option<DateTime<Utc>>,
    /// The notification's `type` and its `content`.
    #[serde(flatten)]
    pub content: NotificationContent,
}
