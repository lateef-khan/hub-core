use schemars::JsonSchema;
use serde::Serialize;

use super::{Direction, Outcome, StaffLine};

/// One call of `list_calls`.
#[derive(Debug, Clone, PartialEq, Serialize, JsonSchema)]
pub struct ListedCall {
    /// GoTo's id of the call.
    pub id: String,
    /// When it started, in the company's time zone, such as `2026-09-30T10:04:30-05:00`.
    pub started: String,
    pub direction: Direction,
    pub outcome: Outcome,
    /// The company number it came in on or went out from, with its name.
    pub company_line: Option<String>,
    /// Inbound, the staff lines that took part; outbound, the line that placed it.
    pub staff: Vec<StaffLine>,
    /// The queues it went through, when the queue cache has read the call.
    pub queue: Option<String>,
    /// How long the caller waited in those queues, when the queue cache has read the call.
    pub wait_seconds: Option<f64>,
    pub talk_seconds: Option<u32>,
    /// Only the last 4 digits of the party outside, such as `•••0142`, or `hidden`.
    pub outside_number_masked: Option<String>,
}
