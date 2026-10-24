//! The program's shared state.

use std::collections::HashMap;
use std::fmt;
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use chatwoot::ChatwootClient;
use chatwoot::models::Inbox;
use chrono::{DateTime, Utc};

use crate::conversation::{Job, Queues};
use crate::webhook::SeenMessages;

/// Where "now" comes from, so a test can fix the time.
pub type Clock = Arc<dyn Fn() -> DateTime<Utc> + Send + Sync>;

/// How many message ids are remembered to catch a webhook that arrives twice.
const SEEN_CAPACITY: usize = 4096;

/// What the program is set up with besides its clients.
#[derive(Debug, Clone)]
pub struct AppOptions {
    /// The inbox whose working hours are the office hours; none means always open.
    pub hours_inbox: Option<u64>,
    /// A chat idle for longer than this is deleted by the sweep.
    pub chat_idle: Duration,
}

pub struct App<A> {
    pub(crate) assistant: A,
    /// An administrator's token: reads, and changes that a bot may not make.
    pub(crate) staff: ChatwootClient,
    /// The agent bot's token: answers, and the hand-off to staff.
    pub(crate) bot: ChatwootClient,
    pub(crate) options: AppOptions,
    pub(crate) clock: Clock,
    pub(crate) seen: Mutex<SeenMessages>,
    pub(crate) queues: Mutex<Queues<Job>>,
    /// The hours inbox as last read.
    pub(crate) hours: tokio::sync::Mutex<Option<(Instant, Inbox)>>,
}

impl<A> App<A> {
    pub fn new(
        assistant: A,
        staff: ChatwootClient,
        bot: ChatwootClient,
        options: AppOptions,
        clock: Clock,
    ) -> Arc<Self> {
        Arc::new(Self {
            assistant,
            staff,
            bot,
            options,
            clock,
            seen: Mutex::new(SeenMessages::new(SEEN_CAPACITY)),
            queues: Mutex::new(Queues::new(HashMap::new())),
            hours: tokio::sync::Mutex::new(None),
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
