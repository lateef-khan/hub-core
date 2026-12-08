use schemars::JsonSchema;
use serde::Deserialize;

use super::{DirectionFilter, Outcome};

/// Which calls `list_calls` lists.
#[derive(Debug, Clone, Deserialize, JsonSchema)]
pub struct ListCallsAsk {
    /// A date (`2026-09-30`, from the start of that day) or a local time (`2026-09-30T14:00`).
    pub from: String,
    /// A date (`2026-09-30`, to the end of that day) or a local time, not included. At most 7
    /// days in total; a date `to` counts its whole day.
    pub to: String,
    #[serde(default)]
    pub direction: DirectionFilter,
    /// Only calls that ended this way.
    pub outcome: Option<Outcome>,
    /// Only the calls of this staff extension, such as `8625`.
    pub user: Option<String>,
    /// Only the calls on this company line: its number, or its name from `phone_directory`.
    pub company_line: Option<String>,
    /// How many calls to give, 1 to 200; 50 when left out.
    pub limit: Option<u32>,
    /// The `next_cursor` of the last answer, for the next calls.
    pub cursor: Option<String>,
}
