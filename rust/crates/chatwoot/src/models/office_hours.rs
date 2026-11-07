use serde::Serialize;

/// Whether the office is open and when it opens next, in the office's own time zone.
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct OfficeHours {
    pub open: bool,
    pub time_zone: String,
    /// The office's day and time now, such as `Thursday 14:05`.
    pub now: String,
    /// `09:00-17:00`, `closed`, `open all day`, or `no hours set`.
    pub today: String,
    /// Such as `Monday 2026-09-28 09:00`; none when open now or when no hours are set.
    pub next_opening: Option<String>,
    /// Whole minutes until the office opens, when that is later today.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub opens_in_minutes: Option<u32>,
}
