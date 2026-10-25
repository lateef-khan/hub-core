use chrono::{DateTime, Utc};
use serde::Deserialize;

use super::CallDirection;

/// What a call event says about the call as a whole.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct CallMetadata {
    /// The same on every event of one call, and the id of its report.
    pub conversation_space_id: String,
    pub direction: Option<CallDirection>,
    pub account_key: Option<String>,
    pub call_created: Option<DateTime<Utc>>,
}
