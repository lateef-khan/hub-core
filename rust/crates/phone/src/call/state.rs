use std::collections::HashSet;

use tokio::time::Instant;

use super::EndReason;
use super::utils::plan_hold::PlanHold;
use crate::ledger::Ledger;

/// What changes during a call, under one lock.
#[derive(Debug)]
pub struct State {
    pub ledger: Ledger,
    /// The caller's words since the last delegation.
    pub caller_words: String,
    pub last_voice: Instant,
    pub last_caller: Instant,
    /// The voice has spoken since the last time this was cleared.
    pub voice_spoke: bool,
    /// Questions to the model that are not answered yet.
    pub open_asks: usize,
    pub plans: PlanHold,
    /// Why the call is ending, once it is.
    pub ending: Option<EndReason>,
    /// The extension a call that is to be put through goes to, until the transfer is sent.
    pub transfer_to: Option<String>,
    /// The ending has been carried out, or is being. It is carried out once.
    pub ending_started: bool,
    /// The ids of the appends the voice has taken.
    pub acked: HashSet<String>,
    pub last_agent_line: String,
    /// The model was asked since the voice's last line.
    pub asked: bool,
    /// When the voice asked "Are you still there?" of a silent line. Cleared when the caller
    /// speaks.
    pub nudged_at: Option<Instant>,
    /// The phone side took the request to put the call through to staff.
    pub refer_accepted: bool,
}

impl State {
    pub fn new(now: Instant) -> Self {
        Self {
            ledger: Ledger::new(),
            caller_words: String::new(),
            last_voice: now,
            last_caller: now,
            voice_spoke: false,
            open_asks: 0,
            plans: PlanHold::default(),
            ending: None,
            transfer_to: None,
            ending_started: false,
            acked: HashSet::new(),
            last_agent_line: String::new(),
            asked: true,
            nudged_at: None,
            refer_accepted: false,
        }
    }
}
