use schemars::JsonSchema;
use serde::Serialize;

use super::{CallCounts, CallStatsRow};

/// The counts of `call_stats`.
#[derive(Debug, Clone, Serialize, JsonSchema)]
pub struct CallStatsAnswer {
    /// The time zone of the days and hours, such as `America/Chicago`.
    pub time_zone: String,
    /// One per group, in order; empty when grouped by `none`.
    pub rows: Vec<CallStatsRow>,
    pub totals: CallCounts,
    /// What the numbers hold and what may be missing. Tell the person.
    pub notes: Vec<String>,
}
