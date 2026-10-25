use serde::{Deserialize, Serialize};
use serde_with::{DefaultOnNull, serde_as};

/// One weekday's hours. `day_of_week` 0 is Sunday.
#[serde_as]
#[derive(Debug, Clone, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct WorkingHours {
    pub day_of_week: u8,
    #[serde_as(as = "DefaultOnNull")]
    #[serde(default)]
    pub closed_all_day: bool,
    #[serde_as(as = "DefaultOnNull")]
    #[serde(default)]
    pub open_all_day: bool,
    pub open_hour: Option<u32>,
    pub open_minutes: Option<u32>,
    pub close_hour: Option<u32>,
    pub close_minutes: Option<u32>,
}
