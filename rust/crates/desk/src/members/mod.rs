//! The Chatwoot users the program looks after: who is a member of the account, and what it
//! takes to make someone one.

mod marker;
mod utils;

use std::collections::BTreeMap;

use chatwoot::models::{AccountRole, Agent, AttributeValue, NewUser};
use chatwoot::{ChatwootClient, Error};
use secrecy::SecretString;
use url::Url;

pub use marker::Marker;
use utils::password::random_password;

/// Chatwoot users, made and put in the account and the inboxes with two tokens: the Platform
/// App's and an administrator's. The client carries both.
#[derive(Debug, Clone)]
pub struct Members {
    chatwoot: ChatwootClient,
    inbox_ids: Vec<u64>,
}

impl Members {
    pub fn new(chatwoot: ChatwootClient, inbox_ids: Vec<u64>) -> Self {
        Self {
            chatwoot,
            inbox_ids,
        }
    }

    /// The members of the account, agents and administrators.
    pub async fn list(&self) -> Result<Vec<Agent>, Error> {
        self.chatwoot.account_users().list().await
    }

    /// Makes the user, or answers the user that already has this email: Chatwoot adopts that
    /// user and keeps its password.
    pub async fn create_user(&self, name: &str, email: &str) -> Result<u64, Error> {
        let user = self
            .chatwoot
            .platform()
            .create_user(&NewUser {
                name: name.to_owned(),
                email: email.to_owned(),
                password: SecretString::from(random_password()),
            })
            .await?;
        Ok(user.id)
    }

    /// Puts the user in the account as an agent. Chatwoot sets the role on every call, so
    /// calling it for a member turns an administrator into an agent: call it only for a user
    /// that is not in the account.
    pub async fn join_account(&self, user_id: u64) -> Result<(), Error> {
        self.chatwoot
            .platform()
            .add_to_account(user_id, AccountRole::Agent)
            .await
            .map(drop)
    }

    /// Takes the user out of the account. Chatwoot unassigns their conversations and drops
    /// their inbox memberships; the user itself stays.
    pub async fn leave_account(&self, user_id: u64) -> Result<(), Error> {
        self.chatwoot.platform().remove_from_account(user_id).await
    }

    /// Puts the user in each inbox that is set, and keeps the inbox's other members.
    pub async fn join_inboxes(&self, user_id: u64) -> Result<(), Error> {
        for inbox_id in &self.inbox_ids {
            self.chatwoot
                .inboxes()
                .add_members(*inbox_id, &[user_id])
                .await?;
        }
        Ok(())
    }

    /// A one-time link that signs the user in to Chatwoot.
    pub async fn sign_in_link(&self, user_id: u64) -> Result<Url, Error> {
        self.chatwoot.platform().login_link(user_id).await
    }

    /// Saves the marker on the user, keeping the attributes in `existing`.
    pub async fn mark(
        &self,
        user_id: u64,
        existing: Option<&BTreeMap<String, AttributeValue>>,
        marker: &Marker,
    ) -> Result<(), Error> {
        self.chatwoot
            .platform()
            .update_user_custom_attributes(user_id, marker.apply(existing))
            .await
            .map(drop)
    }
}
