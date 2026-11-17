use reqwest::Method;
use serde::Serialize;

use crate::client::Auth;
use crate::models::{Agent, Inbox, InboxChanges, NewWebsiteInbox};
use crate::payload::Payload;
use crate::{ChatwootClient, Error};

#[derive(Serialize)]
struct NewMembers<'a> {
    inbox_id: u64,
    user_ids: &'a [u64],
}

#[derive(Debug, Clone, Copy)]
pub struct Inboxes<'a> {
    client: &'a ChatwootClient,
}

impl<'a> Inboxes<'a> {
    pub(crate) fn new(client: &'a ChatwootClient) -> Self {
        Self { client }
    }

    /// Every inbox of the account.
    pub async fn list(&self) -> Result<Vec<Inbox>, Error> {
        let inboxes: Payload<Vec<Inbox>> = self
            .client
            .get(self.client.account_url("inboxes"), Auth::User)
            .await?;
        Ok(inboxes.payload)
    }

    pub async fn get(&self, id: u64) -> Result<Inbox, Error> {
        self.client
            .get(
                self.client.account_url(&format!("inboxes/{id}")),
                Auth::User,
            )
            .await
    }

    /// Makes a website (live chat widget) inbox. Needs an administrator's token.
    pub async fn create_website(&self, inbox: &NewWebsiteInbox) -> Result<Inbox, Error> {
        let url = self.client.account_url("inboxes");
        self.client.send(Method::POST, url, Auth::User, inbox).await
    }

    pub async fn update(&self, id: u64, changes: &InboxChanges) -> Result<Inbox, Error> {
        let url = self.client.account_url(&format!("inboxes/{id}"));
        self.client
            .send(Method::PATCH, url, Auth::User, changes)
            .await
    }

    /// Adds members to an inbox and keeps the others. Needs an administrator's token.
    pub async fn add_members(&self, id: u64, user_ids: &[u64]) -> Result<Vec<Agent>, Error> {
        let members: Payload<Vec<Agent>> = self
            .client
            .send(
                Method::POST,
                self.client.account_url("inbox_members"),
                Auth::User,
                &NewMembers {
                    inbox_id: id,
                    user_ids,
                },
            )
            .await?;
        Ok(members.payload)
    }
}
