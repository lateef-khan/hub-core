use std::future::Future;
use std::time::Duration;

use open_webui::{Error, OpenWebUiClient};

/// What the sweep asks of Open WebUI. A trait, so a test can stand in for it.
pub trait ChatCleaner: Send + Sync + 'static {
    /// Deletes the chats whose title starts with `prefix` and that were idle longer than
    /// `idle`; returns how many went.
    fn sweep(
        &self,
        prefix: &str,
        idle: Duration,
    ) -> impl Future<Output = Result<usize, Error>> + Send;
}

impl ChatCleaner for OpenWebUiClient {
    async fn sweep(&self, prefix: &str, idle: Duration) -> Result<usize, Error> {
        self.chats().sweep(prefix, idle).await
    }
}
