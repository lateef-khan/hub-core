mod utils;

use std::collections::BTreeSet;

use chrono::{DateTime, NaiveDate, Utc};
use chrono_tz::Tz;
use serde::Deserialize;

use crate::{ClosedDate, OpenNow, SpecialDate, Week};

/// When a team is open: the weekly hours, the days it is closed, and the days with hours of their
/// own, all in one time zone.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Schedule {
    /// An IANA name such as `America/Chicago`, which follows the daylight time of its place.
    #[serde(deserialize_with = "utils::time_zone")]
    pub time_zone: Tz,
    #[serde(default)]
    pub week: Week,
    /// Holidays: closed all day, whatever the weekday says. Required, so a caller that forgot the
    /// holidays gets an error, not an open answer on one; an empty list says there are none.
    pub closed: Vec<ClosedDate>,
    /// Days with their own hours, whatever the weekday says.
    #[serde(default)]
    pub special: Vec<SpecialDate>,
}

impl Schedule {
    /// Whether the team is open at `now`, and when it opens next. A date listed twice, in
    /// `closed` or `special`, is an error: the answer would depend on the order.
    pub fn open_now(&self, now: DateTime<Utc>) -> Result<OpenNow, String> {
        let mut seen: BTreeSet<NaiveDate> = BTreeSet::new();
        let dates = self
            .closed
            .iter()
            .map(|closed| closed.date)
            .chain(self.special.iter().map(|special| special.date));
        for date in dates {
            if !seen.insert(date) {
                return Err(format!(
                    "{date} is listed more than once under `closed` and `special`"
                ));
            }
        }
        Ok(utils::open_now(self, now))
    }
}
