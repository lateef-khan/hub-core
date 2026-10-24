//! Deletes the chats of conversations that went quiet.

use std::sync::Arc;
use std::time::Duration;

use tokio::time::{MissedTickBehavior, interval};

use crate::app::App;
use crate::assistant::Assistant;
use crate::conversation::TITLE_PREFIX;

const EVERY: Duration = Duration::from_secs(600);

/// Sweeps at once and then every ten minutes, for as long as the program runs.
pub async fn run<A: Assistant>(app: Arc<App<A>>) {
    let mut ticker = interval(EVERY);
    ticker.set_missed_tick_behavior(MissedTickBehavior::Delay);
    loop {
        ticker.tick().await;
        match app
            .assistant
            .sweep(TITLE_PREFIX, app.options.chat_idle)
            .await
        {
            Ok(0) => {}
            Ok(deleted) => tracing::info!(deleted, "swept idle chats"),
            Err(error) => tracing::warn!(%error, "could not sweep idle chats"),
        }
    }
}
