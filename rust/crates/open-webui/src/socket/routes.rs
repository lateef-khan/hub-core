use std::collections::HashMap;
use std::sync::{Arc, Mutex, MutexGuard};

use tokio::sync::mpsc::{UnboundedReceiver, UnboundedSender, unbounded_channel};

use super::SocketEvent;
use crate::Error;

#[derive(Debug, Default)]
struct State {
    closed: bool,
    senders: HashMap<String, UnboundedSender<SocketEvent>>,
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
    routes: Arc<Routes>,
    receiver: UnboundedReceiver<SocketEvent>,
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
        if state
            .senders
            .get(chat_id)
            .is_some_and(|sender| !sender.is_closed())
        {
            return Err(Error::ChatBusy);
        }
        let (sender, receiver) = unbounded_channel();
        state.senders.insert(chat_id.to_owned(), sender);
        Ok(Subscription {
            chat_id: chat_id.to_owned(),
            routes: self.clone(),
            receiver,
        })
    }

    pub(crate) fn deliver(&self, chat_id: &str, event: SocketEvent) {
        if let Some(sender) = self.state().senders.get(chat_id) {
            let _ = sender.send(event);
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
        self.routes.state().senders.remove(&self.chat_id);
    }
}
