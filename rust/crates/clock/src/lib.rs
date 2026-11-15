//! The clock tool: the model gives a weekly schedule and the program says, from the real clock,
//! whether it is open now and when it opens next. The model never works out a time itself.
//!
//! `POST /open_now` on the private routes takes:
//!
//! ```json
//! {
//!   "time_zone": "America/Chicago",
//!   "week": { "mon": "09:00-17:00", "tue": "09:00-17:00" },
//!   "closed": [{ "date": "2026-11-26", "name": "Thanksgiving" }],
//!   "special": [{ "date": "2026-12-31", "hours": "09:00-12:00", "name": "New Year's Eve" }]
//! }
//! ```
//!
//! A weekday that is not in `week` is closed. `closed` days are closed all day, and a `special`
//! day has the hours it gives, whatever its weekday says. `name` is optional. A `closed` entry may
//! also be the bare date text. `now` (an RFC 3339 time) is optional and is for tests; without it
//! the answer is for the real time.

mod clock_feature;
mod closed_date;
mod day_hours;
mod open_now;
mod request;
mod routes;
mod schedule;
mod special_date;
mod week;

pub use clock_feature::ClockFeature;
pub use closed_date::ClosedDate;
pub use day_hours::DayHours;
pub use open_now::OpenNow;
pub use request::OpenNowRequest;
pub use routes::router;
pub use schedule::Schedule;
pub use special_date::SpecialDate;
pub use week::Week;
