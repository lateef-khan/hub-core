use schemars::JsonSchema;
use serde::Deserialize;

use super::{CallGroupBy, DirectionFilter};

/// What `call_stats` counts.
#[derive(Debug, Clone, Deserialize, JsonSchema)]
pub struct CallStatsAsk {
    /// The first day, such as `2026-09-01`, in the company's time zone.
    pub from: String,
    /// The last day, included, such as `2026-09-30`. At most 92 days in total, both days included.
    pub to: String,
    #[serde(default)]
    pub group_by: CallGroupBy,
    #[serde(default)]
    pub direction: DirectionFilter,
    /// Count staff-to-staff calls too. Off by default: only calls with a party outside count.
    #[serde(default)]
    pub include_internal: bool,
    /// Only the calls of this staff extension, such as `8625` (see `phone_directory`).
    pub user: Option<String>,
    /// Only the calls on this company line: its number, or its name from `phone_directory`.
    pub company_line: Option<String>,
}
