use reqwest::Method;
use serde::Serialize;

use crate::client::Auth;
use crate::models::{AgentBot, NewAgentBot};
use crate::{ChatwootClient, Error};

#[derive(Serialize)]
struct BotChoice {
    agent_bot: Option<u64>,
}

/// The account's agent bots. Needs an administrator's token.
#[derive(Debug, Clone, Copy)]
pub struct AgentBots<'a> {
    client: &'a ChatwootClient,
}

impl<'a> AgentBots<'a> {
    pub(crate) fn new(client: &'a ChatwootClient) -> Self {
        Self { client }
    }

    pub async fn list(&self) -> Result<Vec<AgentBot>, Error> {
        self.client
            .get(self.client.account_url("agent_bots"), Auth::User)
            .await
    }

    pub async fn create(&self, bot: &NewAgentBot) -> Result<AgentBot, Error> {
        let url = self.client.account_url("agent_bots");
        self.client.send(Method::POST, url, Auth::User, bot).await
    }

    pub async fn update(&self, id: u64, bot: &NewAgentBot) -> Result<AgentBot, Error> {
        let url = self.client.account_url(&format!("agent_bots/{id}"));
        self.client.send(Method::PATCH, url, Auth::User, bot).await
    }

    pub async fn delete(&self, id: u64) -> Result<(), Error> {
        let url = self.client.account_url(&format!("agent_bots/{id}"));
        self.client
            .send_unit(Method::DELETE, url, Auth::User, &())
            .await
    }

    /// Makes the bot answer the inbox's new conversations; `None` takes the bot off.
    pub async fn set_for_inbox(&self, inbox_id: u64, bot_id: Option<u64>) -> Result<(), Error> {
        let url = self
            .client
            .account_url(&format!("inboxes/{inbox_id}/set_agent_bot"));
        self.client
            .send_unit(
                Method::POST,
                url,
                Auth::User,
                &BotChoice { agent_bot: bot_id },
            )
            .await
    }
}
