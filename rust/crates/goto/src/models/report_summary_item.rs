use chrono::{DateTime, Utc};
use serde::Deserialize;
use serde_with::{DefaultOnError, DefaultOnNull, VecSkipError, serde_as};

use super::{CallDirection, CallerOutcome, SummaryParty};

/// One item of the report summaries list, as GoTo sends it: one finished call.
#[serde_as]
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct ReportSummaryItem {
    pub conversation_space_id: Option<String>,
    pub call_created: Option<DateTime<Utc>>,
    /// When the phone system took the call. A dial plan takes an inbound call at once, so this
    /// does not say that a person answered.
    pub call_answered: Option<DateTime<Utc>>,
    pub call_ended: Option<DateTime<Utc>>,
    pub direction: Option<CallDirection>,
    /// An outcome that cannot be read is `None`.
    #[serde_as(as = "DefaultOnError")]
    #[serde(default)]
    pub caller_outcome: Option<CallerOutcome>,
    /// Such as `DIRECT`.
    pub call_initiator: Option<String>,
    /// Inbound from outside, its type is the company number called; outbound, the staff line.
    #[serde_as(as = "DefaultOnError")]
    #[serde(default)]
    pub caller: Option<SummaryParty>,
    /// The parties in the call after it was answered: inbound, the staff lines; outbound, the
    /// number dialed. Can be empty.
    #[serde_as(as = "DefaultOnNull<VecSkipError<_>>")]
    #[serde(default)]
    pub participants: Vec<SummaryParty>,
}
