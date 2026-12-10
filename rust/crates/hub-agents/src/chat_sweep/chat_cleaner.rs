use std::fmt::Display;
use std::future::Future;
use std::time::Duration;

use agno::AgnoClient;
use open_webui::OpenWebUiClient;

/// What the sweep asks of Open WebUI or of Agno. A trait, so a test can stand in for it.
pub trait ChatCleaner: Send + Sync + 'static {
    type Error: Display + Send;

    /// Deletes the chats whose title (in Agno: whose session user) starts with `prefix` and that
    /// were idle longer than `idle`; returns how many went.
    fn sweep(
        &self,
        prefix: &str,
        idle: Duration,
    ) -> impl Future<Output = Result<usize, Self::Error>> + Send;
}

impl ChatCleaner for OpenWebUiClient {
    type Error = open_webui::Error;

    async fn sweep(&self, prefix: &str, idle: Duration) -> Result<usize, Self::Error> {
        self.chats().sweep(prefix, idle).await
    }
}

impl ChatCleaner for AgnoClient {
    type Error = agno::Error;

    async fn sweep(&self, prefix: &str, idle: Duration) -> Result<usize, Self::Error> {
        self.sessions().sweep(prefix, idle).await
    }
}
