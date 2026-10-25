use reqwest::Method;
use serde::Serialize;

use crate::client::Auth;
use crate::models::{UiSettings, UserProfile};
use crate::{ChatwootClient, Error};

#[derive(Serialize)]
struct Update<'a> {
    profile: ProfileChanges<'a>,
}

#[derive(Serialize)]
struct ProfileChanges<'a> {
    ui_settings: &'a UiSettings,
}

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
    pub async fn update_ui_settings(&self, ui_settings: &UiSettings) -> Result<UserProfile, Error> {
        self.client
            .send(
                Method::PUT,
                self.client.user_url("profile"),
                Auth::User,
                &Update {
                    profile: ProfileChanges { ui_settings },
                },
            )
            .await
    }
}
