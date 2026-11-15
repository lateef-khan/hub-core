use chrono::{DateTime, Utc};
use serde::Deserialize;

use crate::Schedule;

/// The body of `POST /open_now`: a schedule, and optionally the time to answer for.
#[derive(Debug, Clone, Deserialize)]
pub struct OpenNowRequest {
    #[serde(flatten)]
    pub schedule: Schedule,
    /// For tests. Without it the answer is for the real time.
    pub now: Option<DateTime<Utc>>,
}
