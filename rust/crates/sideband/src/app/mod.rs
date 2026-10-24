//! The program's shared state.

mod app_error;
mod run_call;

use std::collections::HashMap;
use std::fmt;
use std::sync::{Arc, Mutex};

use chatwoot::ChatwootClient;
use chatwoot::models::Inbox;
use chrono::{DateTime, Utc};
use standardwebhooks::Webhook;
use tokio::time::Instant;

use crate::assistant::Assistant;
use crate::call::Call;
use crate::phone_file::{PhoneFile, TransferMode};
use crate::phone_system::PhoneSystem;
use crate::sip::{SeenCalls, Sessions};

pub use app_error::AppError;

/// Where "now" comes from, so a test can fix the time.
pub type Clock = Arc<dyn Fn() -> DateTime<Utc> + Send + Sync>;

/// How many call ids are remembered to catch a webhook that arrives twice.
const SEEN_CAPACITY: usize = 512;

/// What the program is set up with besides its clients.
#[derive(Debug, Clone)]
pub struct AppOptions {
    /// The company's `voice/phone.yaml`.
    pub phone: PhoneFile,
    /// What the voice is told to be.
    pub instructions: String,
    /// What the voice says first.
    pub greeting: String,
    /// The number of a caller whose own does not come through.
    pub fallback_number: String,
}

pub struct App<A> {
    pub(crate) assistant: Arc<A>,
    pub(crate) sessions: Arc<dyn Sessions>,
    /// The phone system that transfers a call in mode `goto`.
    pub(crate) phone_system: Option<Arc<dyn PhoneSystem>>,
    pub(crate) chatwoot: ChatwootClient,
    pub(crate) options: AppOptions,
    pub(crate) clock: Clock,
    pub(crate) webhook: Webhook,
    pub(crate) seen: Mutex<SeenCalls>,
    /// The calls that are up, by key.
    pub(crate) calls: tokio::sync::Mutex<HashMap<String, Arc<Call>>>,
    /// The hours inbox as last read.
    pub(crate) hours: tokio::sync::Mutex<Option<(Instant, Inbox)>>,
}

impl<A: Assistant> App<A> {
    /// `webhook_secret` is OpenAI's signing secret (`whsec_...`); one that is not valid base64
    /// is an error here, not at the first call. `phone_system` is needed in transfer mode
    /// `goto` and not used otherwise.
    pub fn new(
        assistant: A,
        sessions: Arc<dyn Sessions>,
        phone_system: Option<Arc<dyn PhoneSystem>>,
        chatwoot: ChatwootClient,
        options: AppOptions,
        webhook_secret: &str,
        clock: Clock,
    ) -> Result<Arc<Self>, AppError> {
        if options.phone.transfer.mode == TransferMode::Goto && phone_system.is_none() {
            return Err(AppError::NoPhoneSystem);
        }
        Ok(Arc::new(Self {
            assistant: Arc::new(assistant),
            sessions,
            phone_system,
            chatwoot,
            options,
            clock,
            webhook: Webhook::new(webhook_secret)?,
            seen: Mutex::new(SeenCalls::new(SEEN_CAPACITY)),
            calls: tokio::sync::Mutex::new(HashMap::new()),
            hours: tokio::sync::Mutex::new(None),
        }))
    }
}

impl<A> App<A> {
    /// The model side, for the sweep of leftover chats.
    pub fn assistant(&self) -> Arc<A> {
        self.assistant.clone()
    }

    /// Puts a call in the list the tools look calls up in.
    pub async fn add_call(&self, call: Arc<Call>) {
        self.calls.lock().await.insert(call.key.clone(), call);
    }

    /// Whether no call is up.
    pub fn calls_is_empty(&self) -> bool {
        self.calls.try_lock().is_ok_and(|calls| calls.is_empty())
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
