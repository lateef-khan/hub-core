use std::sync::Arc;
use std::sync::atomic::{AtomicUsize, Ordering};

use serde_json::{Value, json};
use tokio::sync::mpsc::UnboundedSender;

use super::AppendKind;

/// The events the program sends to the live session. Each gets an id (`c1`, `c2`, ...) that the
/// session names again when it has taken the event.
#[derive(Debug, Clone)]
pub struct Outbox {
    frames: UnboundedSender<String>,
    sent: Arc<AtomicUsize>,
}

impl Outbox {
    pub fn new(frames: UnboundedSender<String>) -> Self {
        Self {
            frames,
            sent: Arc::new(AtomicUsize::new(0)),
        }
    }

    /// Sends the event and gives its id. The frame is dropped when the session is gone.
    pub fn send(&self, mut event: Value) -> String {
        let id = format!("c{}", self.sent.fetch_add(1, Ordering::Relaxed) + 1);
        event["event_id"] = json!(id);
        let _ = self.frames.send(event.to_string());
        id
    }

    /// Sends an event that needs no acknowledgement and no id, such as a frame of audio.
    /// False when the session is gone.
    pub fn send_untracked(&self, event: Value) -> bool {
        self.frames.send(event.to_string()).is_ok()
    }

    /// Gives the voice words. `delegation` is the delegation they answer, or none for words
    /// that belong to no delegation.
    pub fn append(&self, kind: AppendKind, delegation: Option<&str>, content: &str) -> String {
        self.send(json!({
            "type": kind.event_type(),
            "delegation_id": delegation,
            "content": content,
        }))
    }
}
