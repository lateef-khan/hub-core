use chrono::NaiveDate;
use serde::Deserialize;

use crate::DayHours;

/// A day with hours of its own, in place of the weekday's.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct SpecialDate {
    pub date: NaiveDate,
    pub hours: DayHours,
    pub name: Option<String>,
}
