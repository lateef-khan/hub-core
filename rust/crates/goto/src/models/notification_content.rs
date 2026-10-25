use serde::Deserialize;
use serde::de::IgnoredAny;

use super::{CallStateEvent, ReportSummaryEvent};

/// What a notification is about, by its `type`; the body is its `content`.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(from = "ContentWire")]
pub enum NotificationContent {
    /// From a call-events subscription.
    CallState(CallStateEvent),
    /// From a call-reports subscription.
    ReportSummary(ReportSummaryEvent),
    /// A kind this SDK does not read, or a known kind whose content it cannot read, so that one
    /// odd post does not fail the whole notification.
    Other,
}

// Serde's catch-all for an adjacently tagged enum takes no content, so the catch-all here is an
// untagged variant that takes anything.
#[derive(Deserialize)]
#[serde(tag = "type", content = "content")]
enum ContentWire {
    #[serde(rename = "call-state")]
    CallState(CallStateEvent),
    #[serde(rename = "REPORT_SUMMARY")]
    ReportSummary(ReportSummaryEvent),
    #[serde(untagged)]
    Other(IgnoredAny),
}

impl From<ContentWire> for NotificationContent {
    fn from(wire: ContentWire) -> Self {
        match wire {
            ContentWire::CallState(event) => Self::CallState(event),
            ContentWire::ReportSummary(event) => Self::ReportSummary(event),
            ContentWire::Other(_) => Self::Other,
        }
    }
}
