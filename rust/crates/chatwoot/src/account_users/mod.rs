use crate::client::Auth;
use crate::models::Agent;
use crate::{ChatwootClient, Error};

/// The account's members.
#[derive(Debug, Clone, Copy)]
pub struct AccountUsers<'a> {
    client: &'a ChatwootClient,
}

impl<'a> AccountUsers<'a> {
    pub(crate) fn new(client: &'a ChatwootClient) -> Self {
        Self { client }
    }

    /// Every member of the account, agents and administrators.
    pub async fn list(&self) -> Result<Vec<Agent>, Error> {
        self.client
            .get(self.client.account_url("agents"), Auth::User)
            .await
    }
}
