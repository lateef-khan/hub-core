//! The one sweep of the chats the features leave in Open WebUI, and of the sessions they leave
//! in Agno. The chats and phone ask as the same account, so the titles keep their chats apart:
//! `chatwoot:<conversation>` and `call:<key>`, which are also the users of their Agno sessions.
//! Each running feature gives a rule, and the sweep deletes the chats of a rule that were idle
//! longer than the rule says.

mod chat_cleaner;

use std::sync::Arc;
use std::time::Duration;

use hub_host::{ChatRules, Job};
use tokio::time::{MissedTickBehavior, interval};

pub use chat_cleaner::{AgnoCleaner, ChatCleaner};

const EVERY: Duration = Duration::from_secs(600);

#[derive(Debug)]
pub struct ChatSweep<C> {
    cleaner: C,
    rules: ChatRules,
}

impl<C: ChatCleaner> ChatSweep<C> {
    pub fn new(cleaner: C, rules: ChatRules) -> Arc<Self> {
        Arc::new(Self { cleaner, rules })
    }

    /// Sweeps at once and then every ten minutes, for as long as the program runs. The rules
    /// are read at every pass, so a feature that starts late is swept from its start.
    pub async fn run(&self) {
        let mut ticker = interval(EVERY);
        ticker.set_missed_tick_behavior(MissedTickBehavior::Delay);
        loop {
            ticker.tick().await;
            for rule in self.rules.all() {
                match self.cleaner.sweep(rule.prefix, rule.idle).await {
                    Ok(0) => {}
                    Ok(deleted) => {
                        tracing::info!(deleted, prefix = rule.prefix, "swept idle chats");
                    }
                    Err(error) => {
                        tracing::warn!(%error, prefix = rule.prefix, "could not sweep idle chats");
                    }
                }
            }
        }
    }

    /// The sweep as a job for the host to supervise.
    pub fn job(self: &Arc<Self>) -> Job {
        let sweep = self.clone();
        Job::forever("chat-sweep", move || {
            let sweep = sweep.clone();
            async move { sweep.run().await }
        })
    }
}
