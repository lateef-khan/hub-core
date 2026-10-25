use reqwest::Method;
use serde::Serialize;

use crate::client::Auth;
use crate::models;
use crate::{ChatwootClient, Error};

#[derive(Serialize)]
struct Update<'a> {
    notification_settings: &'a models::NotificationSettings,
}

/// The notification settings of the user the client acts as, in this account.
#[derive(Debug, Clone, Copy)]
pub struct NotificationSettings<'a> {
    client: &'a ChatwootClient,
}

impl<'a> NotificationSettings<'a> {
    pub(crate) fn new(client: &'a ChatwootClient) -> Self {
        Self { client }
    }

    pub async fn get(&self) -> Result<models::NotificationSettings, Error> {
        self.client
            .get(self.client.account_url("notification_settings"), Auth::User)
            .await
    }

    /// Chatwoot replaces both lists, so read first and send every flag to keep.
    pub async fn update(
        &self,
        settings: &models::NotificationSettings,
    ) -> Result<models::NotificationSettings, Error> {
        self.client
            .send(
                Method::PATCH,
                self.client.account_url("notification_settings"),
                Auth::User,
                &Update {
                    notification_settings: settings,
                },
            )
            .await
    }
}
