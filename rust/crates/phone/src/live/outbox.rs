use std::sync::Arc;
use std::sync::atomic::{AtomicUsize, Ordering};

use serde::Serialize;
use tokio::sync::mpsc::Sender;
use tokio::sync::mpsc::error::TrySendError;

use super::{AppendKind, ClientEvent};

/// The events the program sends to the live session. Each gets an id (`c1`, `c2`, ...) that the
/// session names again when it has taken the event.
#[derive(Debug, Clone)]
pub struct Outbox {
    frames: Sender<String>,
    sent: Arc<AtomicUsize>,
}

/// An event with the id the session acknowledges it by.
#[derive(Serialize)]
struct Tracked<'a> {
    #[serde(flatten)]
    event: &'a ClientEvent,
    event_id: &'a str,
}

impl Outbox {
    pub fn new(frames: Sender<String>) -> Self {
        Self {
            frames,
            sent: Arc::new(AtomicUsize::new(0)),
        }
    }

    /// Sends the event and gives its id. The frame is dropped when the session is gone, or when
    /// the socket has stalled and the queue is full; an append then waits out its acknowledgement.
    pub fn send(&self, event: &ClientEvent) -> String {
        let id = format!("c{}", self.sent.fetch_add(1, Ordering::Relaxed) + 1);
        self.offer(frame(&Tracked {
            event,
            event_id: &id,
        }));
        id
    }

    /// Sends an event that needs no acknowledgement and no id, such as a frame of audio.
    /// False when the session is gone. A frame that finds the queue full is dropped, because late
    /// audio is worth less than the call going on.
    pub fn send_untracked(&self, event: &ClientEvent) -> bool {
        self.offer(frame(event))
    }

    /// Never waits, so a stalled socket cannot hold up the call. False when the session is gone.
    fn offer(&self, frame: String) -> bool {
        match self.frames.try_send(frame) {
            Ok(()) => true,
            Err(TrySendError::Full(_)) => {
                tracing::warn!("the live session is not taking frames; one is dropped");
                true
            }
            Err(TrySendError::Closed(_)) => false,
        }
    }

    /// Gives the voice words. `delegation` is the delegation they answer, or none for words
    /// that belong to no delegation.
    pub fn append(&self, kind: AppendKind, delegation: Option<&str>, content: &str) -> String {
        self.send(&kind.event(delegation.map(str::to_owned), content.to_owned()))
    }
}

fn frame(event: &impl Serialize) -> String {
    // Every field is a string, a number or a struct of them, which JSON always holds.
    serde_json::to_string(event).expect("a client event is plain JSON")
}

#[cfg(test)]
mod tests {
    use tokio::sync::mpsc;

    use super::*;

    fn audio() -> ClientEvent {
        ClientEvent::InputAudioAppend {
            audio: "AAAA".into(),
        }
    }

    #[test]
    fn a_frame_that_finds_the_queue_full_is_dropped_and_the_session_goes_on() {
        let (frames, mut sent) = mpsc::channel(1);
        let outbox = Outbox::new(frames);

        assert!(outbox.send_untracked(&audio()));
        assert!(outbox.send_untracked(&audio()));

        assert!(sent.try_recv().is_ok());
        assert!(sent.try_recv().is_err());
    }

    #[test]
    fn a_frame_for_a_closed_session_reports_the_session_gone() {
        let (frames, sent) = mpsc::channel(1);
        let outbox = Outbox::new(frames);
        drop(sent);

        assert!(!outbox.send_untracked(&audio()));
    }
}
