use std::time::Duration;

use chrono::{DateTime, Utc};
use chrono_tz::Tz;

/// How often and how far back the catch-up looks, and how long the copy waits on GoTo and Chatwoot.
#[derive(Debug, Clone)]
pub struct CallLogOptions {
    /// Where the first catch-up after a start begins, for a backfill. The passes after it look
    /// back `catch_up_window`.
    pub catch_up_from: Option<DateTime<Utc>>,
    /// How often the catch-up runs. The first pass runs at start.
    pub catch_up_every: Duration,
    /// How far back each pass looks. Longer than `catch_up_every`, so a call GoTo reports late
    /// is still in the next pass; a call already copied is found and left alone.
    pub catch_up_window: Duration,
    /// The waits before each new try at a report GoTo does not have yet.
    pub report_waits: Vec<Duration>,
    /// The waits before each new try at resolving a conversation the copy created.
    pub resolve_waits: Vec<Duration>,
    /// The zone every note's time is shown in.
    pub time_zone: Tz,
}

impl Default for CallLogOptions {
    fn default() -> Self {
        Self {
            catch_up_from: None,
            catch_up_every: Duration::from_secs(10 * 60),
            catch_up_window: Duration::from_secs(2 * 3600),
            report_waits: [30, 60, 60].map(Duration::from_secs).to_vec(),
            resolve_waits: [1, 5].map(Duration::from_secs).to_vec(),
            time_zone: Tz::UTC,
        }
    }
}
