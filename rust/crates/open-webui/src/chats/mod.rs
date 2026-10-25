mod chat;
mod chat_history;
mod chat_message;
mod utils;

use std::time::{Duration, SystemTime, UNIX_EPOCH};

use reqwest::Method;
use serde::{Deserialize, Serialize};

use crate::models::{ChatRef, ChatSummary, SeedMessage};
use crate::{Error, OpenWebUiClient};
pub(crate) use chat::Chat;
pub(crate) use chat_history::ChatHistory;
pub(crate) use chat_message::ChatMessage;
pub(crate) use utils::history::{Turn, append_turn};
use utils::{history, idle::idle_chats};

/// A chat list longer than this many pages is taken to be a server that ignores `page`.
const MAX_PAGES: u32 = 1000;

/// Saved chats. A program finds its own chats again by title and keeps no list of them.
#[derive(Debug, Clone, Copy)]
pub struct Chats<'a> {
    client: &'a OpenWebUiClient,
}

#[derive(Deserialize)]
struct Created {
    id: String,
}

#[derive(Deserialize)]
struct Titled {
    title: String,
}

/// A chat record as the chat calls answer it; only its `chat` object is used.
#[derive(Deserialize)]
struct ChatRecord {
    chat: Option<Chat>,
}

/// The body that makes or saves a chat.
#[derive(Serialize)]
struct ChatBody<'a> {
    chat: &'a Chat,
}

impl<'a> Chats<'a> {
    pub(crate) fn new(client: &'a OpenWebUiClient) -> Self {
        Self { client }
    }

    /// The chat with exactly this title, if there is one.
    pub async fn find_by_title(&self, title: &str) -> Result<Option<ChatRef>, Error> {
        Ok(self
            .list_all()
            .await?
            .into_iter()
            .find(|chat| chat.title == title)
            .map(|chat| ChatRef { id: chat.id }))
    }

    /// Makes a chat that starts with `seed`, oldest message first.
    pub async fn create(&self, title: &str, seed: Vec<SeedMessage>) -> Result<ChatRef, Error> {
        let chat = history::new_chat(title, &seed, now());
        let url = self.client.url(&["api", "v1", "chats", "new"]);
        let created: Created = self
            .client
            .send(Method::POST, url, &ChatBody { chat: &chat })
            .await?;
        Ok(ChatRef { id: created.id })
    }

    pub async fn delete(&self, id: &str) -> Result<(), Error> {
        let url = self.client.url(&["api", "v1", "chats", id]);
        self.client.send_unit(Method::DELETE, url, &()).await
    }

    pub async fn title_of(&self, id: &str) -> Result<String, Error> {
        let titled: Titled = self.client.get(self.chat_url(id)).await?;
        Ok(titled.title)
    }

    /// The chats whose title starts with `prefix`.
    pub async fn list_titled(&self, prefix: &str) -> Result<Vec<ChatSummary>, Error> {
        Ok(self
            .list_all()
            .await?
            .into_iter()
            .filter(|chat| chat.title.starts_with(prefix))
            .collect())
    }

    /// Deletes the chats whose title starts with `prefix` and that were last touched more than
    /// `idle` ago. Returns how many went. A chat that cannot be deleted stays for the next sweep.
    pub async fn sweep(&self, prefix: &str, idle: Duration) -> Result<usize, Error> {
        let stale = idle_chats(self.list_titled(prefix).await?, now(), idle);
        let mut deleted = 0;
        for chat in stale {
            if self.delete(&chat.id).await.is_ok() {
                deleted += 1;
            }
        }
        Ok(deleted)
    }

    /// The chat as Open WebUI stores it (the `chat` object of the record).
    pub(crate) async fn load(&self, id: &str) -> Result<Chat, Error> {
        let record: ChatRecord = self.client.get(self.chat_url(id)).await?;
        record
            .chat
            .ok_or_else(|| Error::Unexpected("the chat record has no chat".into()))
    }

    pub(crate) async fn save(&self, id: &str, chat: &Chat) -> Result<(), Error> {
        let url = self.chat_url(id);
        self.client
            .send_unit(Method::POST, url, &ChatBody { chat })
            .await
    }

    fn chat_url(&self, id: &str) -> url::Url {
        self.client.url(&["api", "v1", "chats", id])
    }

    async fn list_all(&self) -> Result<Vec<ChatSummary>, Error> {
        let mut all = Vec::new();
        for page in 1..=MAX_PAGES {
            let mut url = self.client.url(&["api", "v1", "chats", ""]);
            url.query_pairs_mut().append_pair("page", &page.to_string());
            let batch: Vec<ChatSummary> = self.client.get(url).await?;
            if batch.is_empty() {
                return Ok(all);
            }
            all.extend(batch);
        }
        Err(Error::TooManyPages(MAX_PAGES))
    }
}

pub(crate) fn now() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs()
}
