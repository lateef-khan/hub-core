use serde::Deserialize;

use super::{CallDirection, CallParticipant};

/// One item of the report-summaries list, as GoTo sends it.
#[derive(Debug, Deserialize)]
#[serde(rename_all = "camelCase")]
pub(crate) struct ReportSummaryItem {
    pub(crate) conversation_space_id: Option<String>,
    pub(crate) direction: Option<CallDirection>,
    #[serde(default)]
    pub(crate) participants: Vec<CallParticipant>,
}
