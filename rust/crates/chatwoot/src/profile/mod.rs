use reqwest::Method;
use serde_json::{Map, Value, json};

use crate::client::Auth;
use crate::models::UserProfile;
use crate::{ChatwootClient, Error};

/// The profile of the user the client acts as. Chatwoot has no call to change another user's
/// profile, so use [`ChatwootClient::acting_as`] with that user's token.
#[derive(Debug, Clone, Copy)]
pub struct Profile<'a> {
    client: &'a ChatwootClient,
}

impl<'a> Profile<'a> {
    pub(crate) fn new(client: &'a ChatwootClient) -> Self {
        Self { client }
    }

    pub async fn get(&self) -> Result<UserProfile, Error> {
        self.client
            .get(self.client.user_url("profile"), Auth::User)
            .await
    }

    /// Chatwoot replaces the whole map, so send every setting the user should keep.
    pub async fn update_ui_settings(
        &self,
        ui_settings: &Map<String, Value>,
    ) -> Result<UserProfile, Error> {
        self.client
            .send(
                Method::PUT,
                self.client.user_url("profile"),
                Auth::User,
                &json!({ "profile": { "ui_settings": ui_settings } }),
            )
            .await
    }
}
