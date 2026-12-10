use std::collections::HashMap;
use std::fmt::Display;
use std::future::Future;
use std::sync::{Mutex, PoisonError};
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

/// The sweep of the sessions in Agno. It keeps, for each prefix, the page its next pass starts
/// at, so each pass reads a few pages and a round of passes reads the whole list.
#[derive(Debug)]
pub struct AgnoCleaner {
    client: AgnoClient,
    pages: Mutex<HashMap<String, u32>>,
}

impl AgnoCleaner {
    pub fn new(client: AgnoClient) -> Self {
        Self {
            client,
            pages: Mutex::default(),
        }
    }

    fn pages(&self) -> std::sync::MutexGuard<'_, HashMap<String, u32>> {
        self.pages.lock().unwrap_or_else(PoisonError::into_inner)
    }
}

impl ChatCleaner for AgnoCleaner {
    type Error = agno::Error;

    async fn sweep(&self, prefix: &str, idle: Duration) -> Result<usize, Self::Error> {
        let page = self.pages().get(prefix).copied().unwrap_or(1);
        let pass = self.client.sessions().sweep(prefix, idle, page).await?;
        match pass.next_page {
            Some(next) => self.pages().insert(prefix.to_owned(), next),
            None => self.pages().remove(prefix),
        };
        Ok(pass.deleted)
    }
}
