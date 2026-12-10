use std::collections::{BTreeMap, BTreeSet};

use goto::models::{AgentStatus, AgentSuperstate};

use crate::queue_cache::MissedRing;
use crate::tools::{AgentStatsRow, PauseUse};
use crate::utils::numbers::percent;

/// One agent's states and missed rings, counted as GoTo's Agent performance board counts them.
/// Each state comes once, though GoTo sends it once per queue.
#[derive(Debug, Default)]
pub(crate) struct AgentTally {
    queues: BTreeSet<String>,
    available_ms: u64,
    working_ms: u64,
    paused_ms: u64,
    handled: u32,
    talking_ms: u64,
    /// The board cuts each wrap-up down to whole seconds before it adds them.
    wrap_up_seconds: u64,
    pauses: BTreeMap<String, (u32, u64)>,
    missed_ring_ms: Vec<u64>,
}

impl AgentTally {
    /// Adds a state seen for the first time, and the queue of every copy of it.
    pub(crate) fn add_queue(&mut self, status: &AgentStatus) {
        if let Some(queue) = status.queue_id.as_ref().or(status.queue_name.as_ref()) {
            self.queues.insert(queue.clone());
        }
    }

    pub(crate) fn add_state(&mut self, status: &AgentStatus) {
        let ms = status.duration.unwrap_or(0);
        let substate = status.substate.as_deref().unwrap_or_default();
        match status.superstate {
            Some(AgentSuperstate::Available) => self.available_ms += ms,
            Some(AgentSuperstate::Working) => {
                self.working_ms += ms;
                match substate {
                    "TALKING" => {
                        self.handled += 1;
                        self.talking_ms += ms;
                    }
                    "WRAPUP" => self.wrap_up_seconds += ms / 1000,
                    _ => {}
                }
            }
            Some(AgentSuperstate::Paused) => {
                self.paused_ms += ms;
                let reason = if substate.is_empty() {
                    "no reason"
                } else {
                    substate
                };
                let pause = self.pauses.entry(reason.to_owned()).or_default();
                pause.0 += 1;
                pause.1 += ms;
            }
            _ => {}
        }
    }

    pub(crate) fn add_missed_ring(&mut self, ring: &MissedRing) {
        self.missed_ring_ms.push(ring.ring_ms);
    }

    pub(crate) fn row(&self, agent: String) -> AgentStatsRow {
        let utilized_ms = self.available_ms + self.working_ms;
        let logged_in_ms = utilized_ms + self.paused_ms;
        let handle_ms = self.talking_ms + self.wrap_up_seconds * 1000;
        let missed = u32::try_from(self.missed_ring_ms.len()).unwrap_or(u32::MAX);
        AgentStatsRow {
            agent,
            queues: u32::try_from(self.queues.len()).unwrap_or(u32::MAX),
            logged_in_seconds: logged_in_ms / 1000,
            available_seconds: self.available_ms / 1000,
            working_seconds: self.working_ms / 1000,
            paused_seconds: self.paused_ms / 1000,
            total_utilized_seconds: utilized_ms / 1000,
            utilization_percent: share(utilized_ms, logged_in_ms),
            occupancy_percent: share(self.working_ms, utilized_ms),
            handled_calls: self.handled,
            talk_and_hold_seconds: self.talking_ms / 1000,
            wrap_up_seconds: self.wrap_up_seconds,
            handle_seconds: handle_ms / 1000,
            handle_seconds_avg: (self.handled > 0)
                .then(|| handle_ms / u64::from(self.handled) / 1000),
            missed_rings: missed,
            missed_ring_percent: percent(missed, self.handled + missed),
            missed_ring_seconds_avg: (missed > 0)
                .then(|| self.missed_ring_ms.iter().sum::<u64>() / u64::from(missed) / 1000),
            pauses: self
                .pauses
                .iter()
                .map(|(reason, (count, ms))| PauseUse {
                    reason: reason.clone(),
                    count: *count,
                    seconds: ms / 1000,
                })
                .collect(),
        }
    }
}

/// `part / whole` of two spans as a percent to 2 places.
#[expect(clippy::cast_precision_loss)]
fn share(part: u64, whole: u64) -> Option<f64> {
    (whole > 0).then(|| crate::utils::numbers::rounded(part as f64 * 100.0 / whole as f64, 2))
}
