use reqwest::Method;
use serde::Deserialize;

use crate::client::Auth;
use crate::models::{Message, NewMessage};
use crate::payload::Payload;
use crate::{ChatwootClient, Error};

/// Posting messages, and searching them.
#[derive(Debug, Clone, Copy)]
pub struct Messages<'a> {
    client: &'a ChatwootClient,
}

#[derive(Deserialize)]
struct Found {
    messages: Vec<Message>,
}

impl<'a> Messages<'a> {
    pub(crate) fn new(client: &'a ChatwootClient) -> Self {
        Self { client }
    }

    /// Posts a message, or a private note, into a conversation.
    pub async fn create(
        &self,
        conversation_id: u64,
        message: &NewMessage,
    ) -> Result<Message, Error> {
        let url = self
            .client
            .account_url(&format!("conversations/{conversation_id}/messages"));
        self.client
            .send(Method::POST, url, Auth::User, message)
            .await
    }

    /// Messages of every conversation the caller can see, private notes too. The search
    /// index can lag behind a new message.
    pub async fn search(&self, query: &str, page: u32) -> Result<Vec<Message>, Error> {
        let mut url = self.client.account_url("search/messages");
        url.query_pairs_mut()
            .append_pair("q", query)
            .append_pair("page", &page.to_string());
        let found: Payload<Found> = self.client.get(url, Auth::User).await?;
        Ok(found.payload.messages)
    }
}
