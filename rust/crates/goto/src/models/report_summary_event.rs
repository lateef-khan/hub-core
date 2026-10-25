use serde::Deserialize;

/// The content of a `REPORT_SUMMARY` notification: a call's report is ready.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct ReportSummaryEvent {
    /// The call, which [`crate::CallReports::get`] reads the report of.
    pub conversation_space_id: String,
}
