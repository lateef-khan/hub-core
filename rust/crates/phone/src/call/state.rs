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
    /// The caller's last turn: the words since the voice's line before them.
    pub caller_turn: String,
    /// A line of the voice was posted after the caller's last turn.
    pub voice_spoke_since_caller: bool,
    pub last_voice: Instant,
    pub last_caller: Instant,
    /// The voice has spoken since the last time this was cleared.
    pub voice_spoke: bool,
    /// Questions to the model that are not answered yet.
    pub open_asks: usize,
    /// The voice has handed over a question, or the model has been asked one, whether or not it
    /// is answered yet.
    pub asked_backend: bool,
    /// The last finished reply in the call's chat. The next question goes under it, or at the
    /// start of the chat while there is none.
    pub last_reply: Option<String>,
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
    /// The voice handed the caller's request over, and the caller has not made a new request
    /// since: a caller who only says thanks now has nothing the backend must be asked again.
    pub handed_over: bool,
    /// When the voice asked "Are you still there?" of a silent line. Cleared when the caller
    /// speaks.
    pub nudged_at: Option<Instant>,
}

impl State {
    pub fn new(now: Instant) -> Self {
        Self {
            ledger: Ledger::new(),
            caller_words: String::new(),
            caller_turn: String::new(),
            voice_spoke_since_caller: false,
            last_voice: now,
            last_caller: now,
            voice_spoke: false,
            open_asks: 0,
            asked_backend: false,
            last_reply: None,
            plans: PlanHold::default(),
            ending: None,
            transfer_to: None,
            ending_started: false,
            acked: HashSet::new(),
            last_agent_line: String::new(),
            asked: true,
            handed_over: false,
            nudged_at: None,
        }
    }
}
