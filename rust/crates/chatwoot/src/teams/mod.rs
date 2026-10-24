use crate::client::Auth;
use crate::models::Team;
use crate::{ChatwootClient, Error};

/// Teams.
#[derive(Debug, Clone, Copy)]
pub struct Teams<'a> {
    client: &'a ChatwootClient,
}

impl<'a> Teams<'a> {
    pub(crate) fn new(client: &'a ChatwootClient) -> Self {
        Self { client }
    }

    /// Every team in the account. An agent bot's token cannot list them.
    pub async fn list(&self) -> Result<Vec<Team>, Error> {
        self.client
            .get(self.client.account_url("teams"), Auth::User)
            .await
    }
}
