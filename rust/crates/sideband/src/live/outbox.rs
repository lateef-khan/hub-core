use std::sync::Arc;
use std::sync::atomic::{AtomicUsize, Ordering};

use serde::Serialize;
use tokio::sync::mpsc::UnboundedSender;

use super::{AppendKind, ClientEvent};

/// The events the program sends to the live session. Each gets an id (`c1`, `c2`, ...) that the
/// session names again when it has taken the event.
#[derive(Debug, Clone)]
pub struct Outbox {
    frames: UnboundedSender<String>,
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
    pub fn new(frames: UnboundedSender<String>) -> Self {
        Self {
            frames,
            sent: Arc::new(AtomicUsize::new(0)),
        }
    }

    /// Sends the event and gives its id. The frame is dropped when the session is gone.
    pub fn send(&self, event: &ClientEvent) -> String {
        let id = format!("c{}", self.sent.fetch_add(1, Ordering::Relaxed) + 1);
        let _ = self.frames.send(frame(&Tracked {
            event,
            event_id: &id,
        }));
        id
    }

    /// Sends an event that needs no acknowledgement and no id, such as a frame of audio.
    /// False when the session is gone.
    pub fn send_untracked(&self, event: &ClientEvent) -> bool {
        self.frames.send(frame(event)).is_ok()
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
