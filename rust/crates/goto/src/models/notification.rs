use chrono::{DateTime, Utc};
use serde::Deserialize;

use super::NotificationContent;

/// One post GoTo sends to a webhook channel. Call events and call reports share the channel.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct Notification {
    /// Such as `call-events` or `call-events-report`.
    pub source: Option<String>,
    /// When GoTo sent it; a report notification has none.
    pub timestamp: Option<DateTime<Utc>>,
    /// The notification's `type` and its `content`.
    #[serde(flatten)]
    pub content: NotificationContent,
}
