use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

/// How `call_stats` splits its counts into rows. Days, weeks, months, weekdays and hours are by
/// when the call started, in the company's time zone.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq, Serialize, Deserialize, JsonSchema)]
#[serde(rename_all = "snake_case")]
pub enum CallGroupBy {
    /// Only the totals.
    #[default]
    None,
    Day,
    /// Weeks start on Monday; the row is named by that Monday.
    Week,
    Month,
    /// Monday to Sunday, every week of the range added together.
    Weekday,
    /// 00:00 to 23:00, every day of the range added together.
    Hour,
    /// Per staff line: on an inbound call each line that took part, on an outbound call the
    /// line that placed it. A call two people took counts in both rows.
    User,
    /// Per company number the call came in on or went out from.
    CompanyLine,
    Direction,
}
