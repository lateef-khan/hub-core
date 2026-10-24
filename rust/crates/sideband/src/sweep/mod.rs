//! Deletes the chats of calls that a crash left behind.

use std::sync::Arc;
use std::time::Duration;

use tokio::time::{MissedTickBehavior, interval};

use crate::assistant::Assistant;

/// Every call's chat starts with this.
pub const TITLE_PREFIX: &str = "call:";

const EVERY: Duration = Duration::from_secs(600);

/// Sweeps at once and then every ten minutes, for as long as the program runs. A call's chat
/// is deleted when the call ends, so a chat idle for `idle` is a leftover: no call lasts that
/// long.
pub async fn run<A: Assistant>(assistant: Arc<A>, idle: Duration) {
    let mut ticker = interval(EVERY);
    ticker.set_missed_tick_behavior(MissedTickBehavior::Delay);
    loop {
        ticker.tick().await;
        match assistant.sweep(TITLE_PREFIX, idle).await {
            Ok(0) => {}
            Ok(deleted) => tracing::info!(deleted, "swept leftover call chats"),
            Err(error) => tracing::warn!(%error, "could not sweep leftover call chats"),
        }
    }
}

#[cfg(test)]
mod tests;
