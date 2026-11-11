//! One phone call: what the caller and the voice said, the questions the voice hands to the
//! model, and the record of it all in Chatwoot.

mod delegate;
mod end_reason;
mod endings;
mod leg;
mod leg_error;
mod office;
mod plan;
mod recovery;
mod refer;
mod serve;
mod silence;
mod state;
mod utils;
mod warm_up;

use std::sync::{Arc, Mutex, MutexGuard, OnceLock};
use std::time::Duration;

use open_webui::models::ChatRef;
use tokio::sync::mpsc::Sender;
use tokio::sync::mpsc::error::TrySendError;
use tokio::sync::{Notify, watch};
use tokio::time::Instant;
use tracing::Span;

use crate::desk::DeskMessage;
use crate::ledger::{Line, Speaker};
use crate::live::{AppendKind, Outbox};
use crate::phone_file::TransferLine;
use crate::watchdog::utils::courtesy::is_courtesy;
use refer::Refer;

pub use end_reason::EndReason;
pub use endings::{ALREADY_ENDING, CALL_ENDS, CONNECTING};
pub use leg::Leg;
pub use leg_error::LegError;
pub use office::Office;
pub(crate) use state::State;
pub(crate) use utils::caller_number::caller_number;
pub use warm_up::{CALLER_NUMBER_KEY, WARM_UP_TEXT};

/// A call's chat in Open WebUI is titled this and the call's key.
pub const TITLE_PREFIX: &str = "call:";

/// A line that has been quiet this long is over.
const LINE_QUIET: Duration = Duration::from_millis(1500);

/// The voice has to be quiet this long before a hang-up or a transfer.
const VOICE_QUIET: Duration = Duration::from_millis(2500);

/// A hang-up the phone side keeps refusing is tried this often, this far apart; after that the
/// call is ended here, so it never stays up with nobody able to end it.
const HANG_UP_TRIES: u32 = 3;
const HANG_UP_RETRY: Duration = Duration::from_secs(2);

/// How long to wait for the voice to take an append before going on.
const ACK_LIMIT: Duration = Duration::from_secs(30);

pub struct Call {
    pub key: String,
    /// The span of the whole call; each turn's span is a child of it.
    pub(crate) span: Span,
    pub(crate) title: String,
    started: Instant,
    pub(crate) out: Outbox,
    desk: Sender<DeskMessage>,
    pub(crate) leg: Arc<dyn Leg>,
    /// Asked when a transfer fails, to tell the caller the truth about the hours.
    office: Arc<dyn Office>,
    state: Mutex<State>,
    /// Where the call is put through when the model cannot answer. Unset: the caller is only told
    /// sorry.
    failure_transfer: OnceLock<TransferLine>,
    /// Woken when the voice acknowledges an append, and when the call closes.
    acks: Notify,
    closed: watch::Sender<bool>,
    refer: watch::Sender<Refer>,
    /// The call's chat in Open WebUI, made by the warm-up or the first question.
    pub(crate) chat: tokio::sync::Mutex<Option<ChatRef>>,
    /// One question at a time: each goes under the answer before it.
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
        desk: Sender<DeskMessage>,
        leg: Arc<dyn Leg>,
        office: Arc<dyn Office>,
    ) -> Arc<Self> {
        let now = Instant::now();
        let span = tracing::info_span!(
            "phone.call",
            call = key,
            end_reason = tracing::field::Empty,
            duration_ms = tracing::field::Empty,
        );
        Arc::new(Self {
            title: format!("{TITLE_PREFIX}{key}"),
            key,
            span,
            started: now,
            out,
            desk,
            leg,
            office,
            state: Mutex::new(State::new(now)),
            failure_transfer: OnceLock::new(),
            acks: Notify::new(),
            closed: watch::Sender::new(false),
            refer: watch::Sender::new(Refer::NotSent),
            chat: tokio::sync::Mutex::new(None),
            ask_turn: tokio::sync::Mutex::new(()),
        })
    }

    /// Sets where the call is put through when the model cannot answer. Set once, before the first
    /// question.
    pub fn set_failure_transfer(&self, line: TransferLine) {
        let _ = self.failure_transfer.set(line);
    }

    /// Says the greeting, which belongs to no delegation. Gives the id of the append.
    pub fn greet(&self, greeting: &str) -> String {
        self.out.append(AppendKind::Commentary, None, greeting)
    }

    /// Ends the call from this side. The first reason stays.
    pub fn hang_up(self: &Arc<Self>, why: EndReason) {
        self.state().ending.get_or_insert(why);
        tracing::info!(call = self.key, ?why, "hanging up");
        let call = self.clone();
        tokio::spawn(async move {
            for attempt in 1..=HANG_UP_TRIES {
                match call.leg.hang_up().await {
                    Ok(()) => return,
                    Err(error) => {
                        tracing::warn!(call = call.key, attempt, %error, "the hang-up failed")
                    }
                }
                tokio::time::sleep(HANG_UP_RETRY).await;
                if call.is_closed() {
                    return;
                }
            }
            tracing::warn!(
                call = call.key,
                "the phone side never took the hang-up; ending the call here"
            );
            call.close();
        });
    }

    /// Waits until the voice has read everything sent up to the append `event_id` and has gone
    /// quiet.
    pub async fn quiet_after(&self, event_id: &str) {
        self.wait_for_ack(event_id).await;
        tokio::time::sleep(Duration::from_millis(500)).await;
        self.wait_for_quiet().await;
    }

    pub(crate) async fn wait_for_quiet(&self) {
        while self.voice_quiet_for() < VOICE_QUIET && !self.is_closed() {
            tokio::time::sleep(Duration::from_millis(200)).await;
        }
    }

    /// Whether the voice has spoken since [`Call::clear_voice_spoke`].
    pub fn voice_has_spoken(&self) -> bool {
        self.state().voice_spoke
    }

    pub fn clear_voice_spoke(&self) {
        self.state().voice_spoke = false;
    }

    /// How many questions to the model wait for their answer.
    pub fn open_asks(&self) -> usize {
        self.state().open_asks
    }

    /// Whether the call is being ended: by the model, by a transfer or by the watchdog.
    pub fn is_ending(&self) -> bool {
        self.state().ending.is_some()
    }

    pub fn voice_quiet_for(&self) -> Duration {
        self.state().last_voice.elapsed()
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
            .unwrap_or_else(std::sync::PoisonError::into_inner)
    }

    /// Words of the caller's transcript.
    pub(crate) fn hear_caller(&self, delta: &str) {
        let mut state = self.state();
        // The voice's line the caller cuts off is posted first, so these words start a new turn.
        let lines = state.ledger.hear(Speaker::Caller, delta);
        self.post(&mut state, lines);

        if std::mem::take(&mut state.voice_spoke_since_caller) {
            // A new turn begins. When the turn before it asked for something, that is a new
            // request, not thanks for the handed-over one.
            if !state.caller_turn.trim().is_empty() && !is_courtesy(&state.caller_turn) {
                state.handed_over = false;
            }
            state.caller_turn.clear();
        }
        state.caller_words.push_str(delta);
        state.caller_turn.push_str(delta);
        state.last_caller = Instant::now();
        state.nudged_at = None;
        drop(state);
    }

    /// Words of the voice's transcript.
    pub(crate) fn hear_voice(&self, delta: &str) {
        let mut state = self.state();
        state.last_voice = Instant::now();
        state.voice_spoke = true;
        let lines = state.ledger.hear(Speaker::Agent, delta);
        self.post(&mut state, lines);
        drop(state);
    }

    /// Closes the open line and posts everything held.
    pub(crate) fn flush_lines(&self) {
        let mut state = self.state();
        let lines = state.ledger.flush();
        self.post(&mut state, lines);
        drop(state);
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

    /// Never waits, because it runs under the call's lock. When Chatwoot is so slow that the
    /// queue is full, the message is dropped rather than held in memory for the rest of the call.
    pub(crate) fn tell_desk(&self, message: DeskMessage) {
        if let Err(TrySendError::Full(_)) = self.desk.try_send(message) {
            tracing::warn!(
                call = self.key,
                "Chatwoot is behind; a message for it is dropped"
            );
        }
    }

    /// The end note waits for room instead: the writer stops only at it, and the writer always
    /// drains the queue, so the wait ends. The transfer note waits the same way.
    pub(crate) async fn end_desk(&self, note: String) {
        let _ = self.desk.send(DeskMessage::Ended(note)).await;
    }

    pub(crate) fn elapsed(&self) -> Duration {
        self.started.elapsed()
    }

    fn post(&self, state: &mut State, lines: Vec<Line>) {
        for line in lines {
            if line.speaker == Speaker::Agent {
                state.last_agent_line.clone_from(&line.text);
                state.voice_spoke_since_caller = true;
                state.asked = false;
            }
            self.tell_desk(DeskMessage::Line(line.speaker, line.text));
        }
    }

    /// A voice that never takes an append must not hold the call up for ever.
    async fn wait_for_ack(&self, event_id: &str) {
        let give_up = Instant::now() + ACK_LIMIT;
        while Instant::now() < give_up {
            let woken = self.acks.notified();
            if self.is_closed() || self.state().acked.contains(event_id) {
                return;
            }
            let _ = tokio::time::timeout(Duration::from_secs(5), woken).await;
        }
        tracing::warn!(call = self.key, event_id, "the voice never took the append");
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
