use std::sync::Arc;
use std::time::Duration;

use tokio::sync::mpsc::Receiver;
use tokio::time::{MissedTickBehavior, interval};
use tracing::{Instrument, field};

use super::endings::TRANSFER_WAIT;
use super::refer::Refer;
use super::utils::ended_note::ended_note;
use super::{Call, EndReason};
use crate::assistant::Assistant;
use crate::live::{AppendKind, LiveEvent};
use crate::watchdog;

/// Told to the voice as soon as it hands a question over.
const WORKING: &str = "The backend is working on it. No answer yet.";

/// How often the call looks at its own clocks.
const TICK: Duration = Duration::from_millis(500);

impl Call {
    /// Serves the session until it closes, then writes the end into Chatwoot and deletes the
    /// call's chat.
    pub async fn serve<A: Assistant>(
        self: &Arc<Self>,
        assistant: &Arc<A>,
        events: Receiver<LiveEvent>,
    ) {
        self.serve_events(assistant, events)
            .instrument(self.span.clone())
            .await;
    }

    async fn serve_events<A: Assistant>(
        self: &Arc<Self>,
        assistant: &Arc<A>,
        mut events: Receiver<LiveEvent>,
    ) {
        let mut ticker = interval(TICK);
        ticker.set_missed_tick_behavior(MissedTickBehavior::Delay);
        loop {
            tokio::select! {
                event = events.recv() => {
                    let Some(event) = event else { break };
                    if !self.handle(assistant, event) {
                        break;
                    }
                }
                _ = ticker.tick() => watchdog::tick(self, assistant),
                () = self.closed() => break,
            }
        }
        self.finish(assistant).await;
    }

    /// False when the session is over.
    fn handle<A: Assistant>(self: &Arc<Self>, assistant: &Arc<A>, event: LiveEvent) -> bool {
        match event {
            LiveEvent::CallerWords(delta) => self.hear_caller(&delta),
            LiveEvent::VoiceWords(delta) => self.hear_voice(&delta),
            LiveEvent::Delegation { id } => self.delegation(assistant, id),
            LiveEvent::Appended { event_id } => self.acknowledge(event_id),
            LiveEvent::Closed { reason } => {
                tracing::info!(call = self.key, ?reason, "the session closed");
                self.state().ending.get_or_insert(EndReason::CallerHungUp);
                return false;
            }
            LiveEvent::Started => {}
            LiveEvent::Error(error) => {
                tracing::warn!(call = self.key, %error, "the session reported a fault")
            }
        }
        true
    }

    /// The voice hands over what the caller said since the last time. Words that were
    /// already answered are not asked again.
    fn delegation<A: Assistant>(self: &Arc<Self>, assistant: &Arc<A>, id: String) {
        self.flush_lines();
        let words = {
            let mut state = self.state();
            state.asked = true;
            state.caller_turn.clear();
            let words = std::mem::take(&mut state.caller_words).trim().to_owned();
            if !words.is_empty() {
                state.open_asks += 1;
                state.asked_backend = true;
                state.handed_over = true;
            }
            words
        };
        tracing::info!(call = self.key, delegation = id, "delegation");
        if words.is_empty() {
            self.out.append(
                AppendKind::Thinking,
                Some(&id),
                "The caller said nothing new since the last answer.",
            );
            return;
        }
        // The voice is told at once, so it does not fill the wait with words of its own.
        self.out.append(AppendKind::Thinking, Some(&id), WORKING);
        let (call, assistant) = (self.clone(), assistant.clone());
        tokio::spawn(async move {
            call.delegate(&assistant, Some(id), words).await;
        });
    }

    async fn finish<A: Assistant>(&self, assistant: &Arc<A>) {
        self.close();
        self.flush_lines();
        // The phone side ends the session as it takes a transfer, so the session can close
        // before the refer's answer is back.
        let mut refer = self.refer.subscribe();
        let _ = tokio::time::timeout(
            TRANSFER_WAIT,
            refer.wait_for(|refer| *refer != Refer::InFlight),
        )
        .await;

        let taken = *self.refer.borrow() == Refer::Taken;
        let reason = match self.state().ending {
            // The transfer was asked for, but the caller left before the phone side took it.
            Some(EndReason::Transferred) if !taken => EndReason::CallerHungUp,
            ending => ending.unwrap_or(EndReason::Other),
        };
        self.span.record("end_reason", field::debug(reason));
        self.span.record(
            "duration_ms",
            u64::try_from(self.elapsed().as_millis()).unwrap_or(u64::MAX),
        );
        self.end_desk(ended_note(self.elapsed(), reason)).await;

        // A question still waiting for its answer has been dropped by now, so the chat is free.
        if let Some(chat) = self.chat.lock().await.take() {
            match assistant.delete_chat(&chat).await {
                Ok(()) => tracing::info!(call = self.key, "the call's chat is deleted"),
                Err(error) => {
                    tracing::warn!(call = self.key, %error, "could not delete the call's chat")
                }
            }
        }
    }
}
