use serde::Deserialize;
use serde_with::{DefaultOnNull, VecSkipError, serde_as};

use super::{CallDirection, CallParticipant};

/// One item of the report-summaries list, as GoTo sends it.
#[serde_as]
#[derive(Debug, Deserialize)]
#[serde(rename_all = "camelCase")]
pub(crate) struct ReportSummaryItem {
    pub(crate) conversation_space_id: Option<String>,
    pub(crate) direction: Option<CallDirection>,
    #[serde_as(as = "DefaultOnNull<VecSkipError<_>>")]
    #[serde(default)]
    pub(crate) participants: Vec<CallParticipant>,
}
