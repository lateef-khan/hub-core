use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};

/// A queue call that rang a staff line, which let it ring out or declined it. As the cache keeps
/// it.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub(crate) struct MissedRing {
    /// The line's name, which is the agent's.
    pub(crate) line: String,
    pub(crate) extension: String,
    pub(crate) rang: DateTime<Utc>,
    pub(crate) ring_ms: u64,
}
