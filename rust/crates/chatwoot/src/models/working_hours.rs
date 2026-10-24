use serde::{Deserialize, Serialize};

/// One weekday's hours. `day_of_week` 0 is Sunday.
#[derive(Debug, Clone, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct WorkingHours {
    pub day_of_week: u8,
    #[serde(default)]
    pub closed_all_day: bool,
    #[serde(default)]
    pub open_all_day: bool,
    pub open_hour: Option<u32>,
    pub open_minutes: Option<u32>,
    pub close_hour: Option<u32>,
    pub close_minutes: Option<u32>,
}
