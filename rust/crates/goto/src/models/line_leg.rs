use chrono::{DateTime, Utc};

/// One time a staff line was in a call: one ring, answered or not. A line rung twice has two.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct LineLeg {
    /// The name GoTo shows for the line.
    pub name: String,
    pub extension: String,
    pub ringing: Option<DateTime<Utc>>,
    pub connected: Option<DateTime<Utc>>,
    /// When it began to disconnect, else the first call state without it, else the call's end.
    pub ended: DateTime<Utc>,
}
