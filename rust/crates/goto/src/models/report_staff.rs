use chrono::{DateTime, Utc};

/// One member of staff in a call report.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ReportStaff {
    /// The name GoTo shows for the line.
    pub name: String,
    /// The extension, such as `8625`.
    pub extension: String,
    /// When their phone first rang, or `None`.
    pub first_ringing: Option<DateTime<Utc>>,
    /// When they first answered, or `None` when they never did.
    pub first_connected: Option<DateTime<Utc>>,
}

impl ReportStaff {
    /// The same person seen again, as a line and as a queue agent, or rung twice: the earliest
    /// of each time.
    pub(crate) fn merge(&mut self, other: &Self) {
        self.first_ringing = earliest(self.first_ringing, other.first_ringing);
        self.first_connected = earliest(self.first_connected, other.first_connected);
    }
}

fn earliest(a: Option<DateTime<Utc>>, b: Option<DateTime<Utc>>) -> Option<DateTime<Utc>> {
    match (a, b) {
        (Some(a), Some(b)) => Some(a.min(b)),
        (a, b) => a.or(b),
    }
}
