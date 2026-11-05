use std::collections::HashMap;
use std::sync::{Arc, Mutex, MutexGuard};

use tokio::sync::mpsc::error::TrySendError;
use tokio::sync::mpsc::{Receiver, Sender, channel};

use super::SocketEvent;
use crate::Error;

/// Events waiting for one chat's reader. One socket carries every chat, so a reader that falls
/// this far behind is cut off rather than allowed to stall the others. Its wait then ends as if
/// the socket closed, and the waiter reads the saved reply instead of the lost events.
const QUEUE_LIMIT: usize = 1024;

#[derive(Debug, Default)]
struct State {
    closed: bool,
    /// Each chat's waiters, by number and channel. Several asks can wait in one chat; each
    /// reads only the events of its own reply. The number lets a waiter remove only itself.
    senders: HashMap<String, Vec<(u64, Sender<SocketEvent>)>>,
    next: u64,
}

/// Who waits for events of which chat. When the socket closes, every waiter's channel closes.
#[derive(Debug, Default)]
pub(crate) struct Routes {
    state: Mutex<State>,
}

/// The events of one chat, until it is dropped.
#[derive(Debug)]
pub(crate) struct Subscription {
    chat_id: String,
    number: u64,
    routes: Arc<Routes>,
    receiver: Receiver<SocketEvent>,
}

impl Routes {
    fn state(&self) -> MutexGuard<'_, State> {
        self.state
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner())
    }

    pub(crate) fn subscribe(self: &Arc<Self>, chat_id: &str) -> Result<Subscription, Error> {
        let mut state = self.state();
        if state.closed {
            return Err(Error::SocketClosed);
        }
        let (sender, receiver) = channel(QUEUE_LIMIT);
        state.next += 1;
        let number = state.next;
        state
            .senders
            .entry(chat_id.to_owned())
            .or_default()
            .push((number, sender));
        drop(state);
        Ok(Subscription {
            chat_id: chat_id.to_owned(),
            number,
            routes: self.clone(),
            receiver,
        })
    }

    pub(crate) fn deliver(&self, chat_id: &str, event: &SocketEvent) {
        let mut state = self.state();
        let Some(senders) = state.senders.get_mut(chat_id) else {
            return;
        };

        senders.retain(|(_, sender)| {
            !matches!(sender.try_send(event.clone()), Err(TrySendError::Full(_)))
        });

        if senders.is_empty() {
            state.senders.remove(chat_id);
        }
    }

    /// Ends every wait: each receiver reads `None` once its queued events are used.
    pub(crate) fn close(&self) {
        let mut state = self.state();
        state.closed = true;
        state.senders.clear();
    }

    pub(crate) fn is_closed(&self) -> bool {
        self.state().closed
    }
}

impl Subscription {
    /// The next event of the chat; `None` when the socket closed.
    pub(crate) async fn recv(&mut self) -> Option<SocketEvent> {
        self.receiver.recv().await
    }
}

impl Drop for Subscription {
    fn drop(&mut self) {
        let mut state = self.routes.state();
        let Some(senders) = state.senders.get_mut(&self.chat_id) else {
            return;
        };

        senders.retain(|(number, _)| *number != self.number);

        if senders.is_empty() {
            state.senders.remove(&self.chat_id);
        }
    }
}

#[cfg(test)]
mod tests {
    use serde::de::IgnoredAny;

    use super::super::EventData;
    use super::*;

    fn event() -> SocketEvent {
        SocketEvent {
            chat_id: Some("chat".into()),
            message_id: None,
            data: EventData::Other(IgnoredAny),
        }
    }

    #[tokio::test]
    async fn a_reader_that_falls_behind_gets_what_was_queued_and_then_the_end() {
        let routes = Arc::new(Routes::default());
        let mut subscription = routes.subscribe("chat").unwrap();

        for _ in 0..=QUEUE_LIMIT {
            routes.deliver("chat", &event());
        }

        for _ in 0..QUEUE_LIMIT {
            assert!(subscription.recv().await.is_some());
        }
        assert_eq!(subscription.recv().await, None);
    }

    #[tokio::test]
    async fn two_asks_in_one_chat_both_hear_its_events() {
        let routes = Arc::new(Routes::default());
        let mut first = routes.subscribe("chat").unwrap();
        let mut second = routes.subscribe("chat").unwrap();

        routes.deliver("chat", &event());

        assert_eq!(first.recv().await, Some(event()));
        assert_eq!(second.recv().await, Some(event()));
    }

    #[tokio::test]
    async fn a_chat_cut_off_can_be_listened_to_again() {
        let routes = Arc::new(Routes::default());
        let behind = routes.subscribe("chat").unwrap();
        for _ in 0..=QUEUE_LIMIT {
            routes.deliver("chat", &event());
        }

        let mut again = routes.subscribe("chat").unwrap();
        drop(behind);
        routes.deliver("chat", &event());

        assert!(again.recv().await.is_some());
    }
}
