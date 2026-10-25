use std::collections::BTreeMap;

use reqwest::Method;
use serde::Serialize;

use crate::client::Auth;
use crate::models::{
    AttributeValue, Conversation, ConversationStatus, FilterCondition, Message, NewConversation,
    ToggleStatusResponse,
};
use crate::payload::Payload;
use crate::{ChatwootClient, Error};

#[derive(Serialize)]
struct Filter<'a> {
    payload: &'a [FilterCondition],
}

#[derive(Serialize)]
struct TeamAssignment {
    team_id: u64,
}

#[derive(Serialize)]
struct AgentAssignment {
    assignee_id: u64,
}

#[derive(Serialize)]
struct StatusChange {
    status: ConversationStatus,
}

#[derive(Serialize)]
struct TypingStatus {
    typing_status: &'static str,
}

#[derive(Serialize)]
struct CustomAttributes<'a> {
    custom_attributes: &'a BTreeMap<String, AttributeValue>,
}

#[derive(Serialize)]
struct Labels<'a> {
    labels: &'a [String],
}

/// Conversations.
#[derive(Debug, Clone, Copy)]
pub struct Conversations<'a> {
    client: &'a ChatwootClient,
}

impl<'a> Conversations<'a> {
    pub(crate) fn new(client: &'a ChatwootClient) -> Self {
        Self { client }
    }

    fn route(&self, id: u64, tail: &str) -> url::Url {
        let route = if tail.is_empty() {
            format!("conversations/{id}")
        } else {
            format!("conversations/{id}/{tail}")
        };
        self.client.account_url(&route)
    }

    pub async fn get(&self, id: u64) -> Result<Conversation, Error> {
        self.client.get(self.route(id, ""), Auth::User).await
    }

    /// With "lock to single conversation" on in the inbox, Chatwoot answers with the
    /// contact's existing conversation, messages and all.
    pub async fn create(&self, conversation: &NewConversation) -> Result<Conversation, Error> {
        let url = self.client.account_url("conversations");
        self.client
            .send(Method::POST, url, Auth::User, conversation)
            .await
    }

    /// The conversations that match every condition, one page (25) at a time from 1.
    pub async fn filter(
        &self,
        conditions: &[FilterCondition],
        page: u32,
    ) -> Result<Vec<Conversation>, Error> {
        let mut url = self.client.account_url("conversations/filter");
        url.query_pairs_mut().append_pair("page", &page.to_string());
        let found: Payload<Vec<Conversation>> = self
            .client
            .send(
                Method::POST,
                url,
                Auth::User,
                &Filter {
                    payload: conditions,
                },
            )
            .await?;
        Ok(found.payload)
    }

    pub async fn assign_team(&self, id: u64, team_id: u64) -> Result<(), Error> {
        self.client
            .send_unit(
                Method::POST,
                self.route(id, "assignments"),
                Auth::User,
                &TeamAssignment { team_id },
            )
            .await
    }

    pub async fn assign_agent(&self, id: u64, user_id: u64) -> Result<(), Error> {
        self.client
            .send_unit(
                Method::POST,
                self.route(id, "assignments"),
                Auth::User,
                &AgentAssignment {
                    assignee_id: user_id,
                },
            )
            .await
    }

    /// An agent bot that opens a pending conversation hands it to staff.
    pub async fn toggle_status(
        &self,
        id: u64,
        status: ConversationStatus,
    ) -> Result<ToggleStatusResponse, Error> {
        let toggled: Payload<ToggleStatusResponse> = self
            .client
            .send(
                Method::POST,
                self.route(id, "toggle_status"),
                Auth::User,
                &StatusChange { status },
            )
            .await?;
        Ok(toggled.payload)
    }

    /// Shows or hides the typing dots to the visitor.
    pub async fn toggle_typing(&self, id: u64, typing: bool) -> Result<(), Error> {
        let status = if typing { "on" } else { "off" };
        self.client
            .send_unit(
                Method::POST,
                self.route(id, "toggle_typing_status"),
                Auth::User,
                &TypingStatus {
                    typing_status: status,
                },
            )
            .await
    }

    pub async fn update_custom_attributes(
        &self,
        id: u64,
        attributes: BTreeMap<String, AttributeValue>,
    ) -> Result<(), Error> {
        self.client
            .send_unit(
                Method::POST,
                self.route(id, "custom_attributes"),
                Auth::User,
                &CustomAttributes {
                    custom_attributes: &attributes,
                },
            )
            .await
    }

    pub async fn labels(&self, id: u64) -> Result<Vec<String>, Error> {
        let listed: Payload<Vec<String>> = self
            .client
            .get(self.route(id, "labels"), Auth::User)
            .await?;
        Ok(listed.payload)
    }

    /// Chatwoot replaces the whole list, so send every label the conversation should keep.
    pub async fn set_labels(&self, id: u64, labels: &[String]) -> Result<Vec<String>, Error> {
        let saved: Payload<Vec<String>> = self
            .client
            .send(
                Method::POST,
                self.route(id, "labels"),
                Auth::User,
                &Labels { labels },
            )
            .await?;
        Ok(saved.payload)
    }

    /// The latest 20 messages, oldest first, or the 20 before the message `before`.
    pub async fn messages(&self, id: u64, before: Option<u64>) -> Result<Vec<Message>, Error> {
        let mut url = self.route(id, "messages");
        if let Some(before) = before {
            url.query_pairs_mut()
                .append_pair("before", &before.to_string());
        }
        let listed: Payload<Vec<Message>> = self.client.get(url, Auth::User).await?;
        Ok(listed.payload)
    }
}
