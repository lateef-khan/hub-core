//! One phone call: what the caller and the voice said, the questions the voice hands to the
//! model, and the record of it all in Chatwoot.

mod delegate;
mod end_reason;
mod leg;
mod serve;
mod state;
mod utils;

use std::sync::{Arc, Mutex, MutexGuard};
use std::time::Duration;

use open_webui::models::ChatRef;
use tokio::sync::{Notify, mpsc::UnboundedSender, watch};
use tokio::time::Instant;

use crate::desk::DeskMessage;
use crate::ledger::{Line, Speaker};
use crate::live::{AppendKind, Outbox};

pub use end_reason::EndReason;
pub use leg::{Leg, LegError};
pub(crate) use state::State;
pub(crate) use utils::caller_number::caller_number;

/// A line that has been quiet this long is over.
const LINE_QUIET: Duration = Duration::from_millis(1500);

/// The voice has to be quiet this long before a hang-up or a transfer.
const VOICE_QUIET: Duration = Duration::from_millis(2500);

pub struct Call {
    pub key: String,
    pub(crate) title: String,
    started: Instant,
    pub(crate) out: Outbox,
    desk: UnboundedSender<DeskMessage>,
    pub(crate) leg: Arc<dyn Leg>,
    state: Mutex<State>,
    /// Woken when the voice acknowledges an append, and when the call closes.
    acks: Notify,
    closed: watch::Sender<bool>,
    /// The call's chat in Open WebUI, made at the first question.
    pub(crate) chat: tokio::sync::Mutex<Option<ChatRef>>,
    /// One question at a time: Open WebUI answers one ask per chat.
    pub(crate) ask_turn: tokio::sync::Mutex<()>,
}

impl std::fmt::Debug for Call {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        formatter
            .debug_struct("Call")
            .field("key", &self.key)
            .finish_non_exhaustive()
    }
}

impl Call {
    pub fn new(
        key: String,
        out: Outbox,
        desk: UnboundedSender<DeskMessage>,
        leg: Arc<dyn Leg>,
    ) -> Arc<Self> {
        let now = Instant::now();
        Arc::new(Self {
            title: format!("call:{key}"),
            key,
            started: now,
            out,
            desk,
            leg,
            state: Mutex::new(State::new(now)),
            acks: Notify::new(),
            closed: watch::Sender::new(false),
            chat: tokio::sync::Mutex::new(None),
            ask_turn: tokio::sync::Mutex::new(()),
        })
    }

    /// Says the greeting, which belongs to no delegation. Gives the id of the append.
    pub fn greet(&self, greeting: &str) -> String {
        self.out.append(AppendKind::Commentary, None, greeting)
    }

    /// Ends the call from this side. The first reason stays.
    pub fn hang_up(&self, why: EndReason) {
        self.state().ending.get_or_insert(why);
        tracing::info!(call = self.key, ?why, "hanging up");
        let (leg, key) = (self.leg.clone(), self.key.clone());
        tokio::spawn(async move {
            if let Err(error) = leg.hang_up().await {
                tracing::warn!(call = key, %error, "the hang-up failed");
            }
        });
    }

    /// Waits until the voice has read everything sent up to the append `event_id` and has gone
    /// quiet.
    pub async fn quiet_after(&self, event_id: &str) {
        self.wait_for_ack(event_id).await;
        tokio::time::sleep(Duration::from_millis(500)).await;
        while self.voice_quiet_for() < VOICE_QUIET && !self.is_closed() {
            tokio::time::sleep(Duration::from_millis(200)).await;
        }
    }

    pub fn is_closed(&self) -> bool {
        *self.closed.borrow()
    }

    pub(crate) async fn closed(&self) {
        let mut closed = self.closed.subscribe();
        let _ = closed.wait_for(|closed| *closed).await;
    }

    pub(crate) fn state(&self) -> MutexGuard<'_, State> {
        self.state
            .lock()
            .expect("the call state lock is never held across a panic")
    }

    /// Words of the caller's transcript.
    pub(crate) fn hear_caller(&self, delta: &str) {
        let mut state = self.state();
        state.caller_words.push_str(delta);
        state.last_caller = Instant::now();
        let lines = state.ledger.hear(Speaker::Caller, delta);
        self.post(&mut state, lines);
    }

    /// Words of the voice's transcript.
    pub(crate) fn hear_voice(&self, delta: &str) {
        let mut state = self.state();
        state.last_voice = Instant::now();
        state.voice_spoke = true;
        let lines = state.ledger.hear(Speaker::Agent, delta);
        self.post(&mut state, lines);
    }

    /// Closes the open line and posts everything held.
    pub(crate) fn flush_lines(&self) {
        let mut state = self.state();
        let lines = state.ledger.flush();
        self.post(&mut state, lines);
    }

    /// Closes a line that has gone quiet.
    pub(crate) fn flush_if_quiet(&self) {
        let quiet = {
            let state = self.state();
            state.last_voice.elapsed().min(state.last_caller.elapsed())
        };
        if quiet >= LINE_QUIET {
            self.flush_lines();
        }
    }

    pub(crate) fn tell_desk(&self, message: DeskMessage) {
        let _ = self.desk.send(message);
    }

    pub(crate) fn elapsed(&self) -> Duration {
        self.started.elapsed()
    }

    fn post(&self, state: &mut State, lines: Vec<Line>) {
        for line in lines {
            if line.speaker == Speaker::Agent {
                state.last_agent_line.clone_from(&line.text);
                state.asked = false;
            }
            self.tell_desk(DeskMessage::Line(line.speaker, line.text));
        }
    }

    fn voice_quiet_for(&self) -> Duration {
        self.state().last_voice.elapsed()
    }

    async fn wait_for_ack(&self, event_id: &str) {
        loop {
            let woken = self.acks.notified();
            if self.is_closed() || self.state().acked.contains(event_id) {
                return;
            }
            let _ = tokio::time::timeout(Duration::from_secs(5), woken).await;
        }
    }

    pub(crate) fn acknowledge(&self, event_id: String) {
        self.state().acked.insert(event_id);
        self.acks.notify_waiters();
    }

    pub(crate) fn close(&self) {
        self.closed.send_replace(true);
        self.acks.notify_waiters();
    }
}
