use serde_json::Value;

use super::json::text;

/// The call a `call-events-report` notification is about: its `conversationSpaceId`. Call events
/// share the webhook, so any other notification gives `None`.
pub fn report_event_call_id(notification: &Value) -> Option<&str> {
    if text(notification, &["source"]) == Some("call-events-report") {
        text(notification, &["content", "conversationSpaceId"])
    } else {
        None
    }
}
