use chrono::{DateTime, Utc};

/// The party outside the company in a call report.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct OutsideParty {
    /// Their number in E.164.
    pub number: String,
    /// The caller-id name of an inbound caller; `None` outbound.
    pub caller_id_name: Option<String>,
    /// When they were first connected, or `None` when they never were.
    pub first_connected: Option<DateTime<Utc>>,
}
