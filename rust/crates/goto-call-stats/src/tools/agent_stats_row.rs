use schemars::JsonSchema;
use serde::Serialize;

use super::PauseUse;

/// One agent's row of GoTo's Agent performance board. Seconds are whole, cut down as the board
/// does.
#[derive(Debug, Clone, PartialEq, Serialize, JsonSchema)]
pub struct AgentStatsRow {
    pub agent: String,
    /// The queues the agent is in.
    pub queues: u32,
    /// Available, working and paused.
    pub logged_in_seconds: u64,
    pub available_seconds: u64,
    /// On a call or in wrap-up.
    pub working_seconds: u64,
    pub paused_seconds: u64,
    /// Available and working: logged in, less paused.
    pub total_utilized_seconds: u64,
    /// `total_utilized / logged_in`.
    pub utilization_percent: Option<f64>,
    /// `working / total_utilized`.
    pub occupancy_percent: Option<f64>,
    /// Queue calls the agent answered.
    pub handled_calls: u32,
    /// Connected to callers, holds included: GoTo's agent history does not split them.
    pub talk_and_hold_seconds: u64,
    pub wrap_up_seconds: u64,
    /// Talk, hold and wrap-up.
    pub handle_seconds: u64,
    /// Per handled call.
    pub handle_seconds_avg: Option<u64>,
    /// Queue calls that rang this agent and that the agent let ring out or declined. A ring
    /// another agent answered, or the caller hung up on, is not one.
    pub missed_rings: u32,
    /// `missed_rings / (handled_calls + missed_rings)`.
    pub missed_ring_percent: Option<f64>,
    pub missed_ring_seconds_avg: Option<u64>,
    /// Each pause reason the agent used.
    pub pauses: Vec<PauseUse>,
}
