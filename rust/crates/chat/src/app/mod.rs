//! The program's shared state.

mod app_options;
mod chat_inbox;

use std::collections::HashMap;
use std::fmt;
use std::sync::{Arc, Mutex};

use chatwoot::ChatwootClient;
use tokio_util::task::TaskTracker;

use crate::conversation::{Job, Queues};
use crate::webhook::SeenMessages;

pub use app_options::AppOptions;
pub use chat_inbox::ChatInbox;

/// How many message ids are remembered to catch a webhook that arrives twice.
const SEEN_CAPACITY: usize = 4096;

pub struct App<A> {
    pub(crate) assistant: A,
    /// An administrator's token: reads, and changes that a bot may not make.
    pub(crate) staff: ChatwootClient,
    /// The agent bot's token: answers, and the hand-off to staff.
    pub(crate) bot: ChatwootClient,
    pub(crate) options: AppOptions,
    /// Where the answer workers run, so a stop can wait for them.
    pub(crate) tracker: TaskTracker,
    pub(crate) seen: Mutex<SeenMessages>,
    pub(crate) queues: Mutex<Queues<Job>>,
}

impl<A> App<A> {
    pub fn new(
        assistant: A,
        staff: ChatwootClient,
        bot: ChatwootClient,
        options: AppOptions,
        tracker: TaskTracker,
    ) -> Arc<Self> {
        Arc::new(Self {
            assistant,
            staff,
            bot,
            options,
            tracker,
            seen: Mutex::new(SeenMessages::new(SEEN_CAPACITY)),
            queues: Mutex::new(Queues::new(HashMap::new())),
        })
    }
}

impl<A> fmt::Debug for App<A> {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        formatter
            .debug_struct("App")
            .field("options", &self.options)
            .finish_non_exhaustive()
    }
}
