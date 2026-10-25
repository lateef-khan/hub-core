use reqwest::Method;
use secrecy::{ExposeSecret, SecretString};
use serde::{Deserialize, Serialize};

use crate::models::User;
use crate::users::random_password;
use crate::{Error, OpenWebUiClient};

/// API keys.
#[derive(Debug, Clone, Copy)]
pub struct Auths<'a> {
    client: &'a OpenWebUiClient,
}

#[derive(Serialize)]
struct SignIn<'a> {
    email: &'a str,
    password: &'a str,
}

#[derive(Deserialize)]
struct SignedIn {
    token: SecretString,
}

#[derive(Deserialize)]
struct ApiKey {
    api_key: SecretString,
}

impl<'a> Auths<'a> {
    pub(crate) fn new(client: &'a OpenWebUiClient) -> Self {
        Self { client }
    }

    /// The API key of `user`; made when the user has none. Safe to run again: a key that
    /// exists is returned, not replaced.
    ///
    /// Open WebUI makes a key only for the user who is signed in, so this gives the account a
    /// new random password (the client's token must be an administrator's), signs in with it,
    /// and asks for the key as that user. The password is never kept.
    pub async fn api_key(&self, user: &User) -> Result<SecretString, Error> {
        let password = random_password();
        self.client
            .users()
            .update(user, &user.name, &user.role, Some(&password))
            .await?;

        let url = self.client.url(&["api", "v1", "auths", "signin"]);
        let signed_in: SignedIn = self
            .client
            .send(
                Method::POST,
                url,
                &SignIn {
                    email: &user.email,
                    password: password.expose_secret(),
                },
            )
            .await?;

        let url = self.client.url(&["api", "v1", "auths", "api_key"]);
        let existing: Option<ApiKey> = match self
            .client
            .send_as(&signed_in.token, Method::GET, url.clone(), &())
            .await
        {
            Ok(key) => Some(key),
            Err(error) if error.is_not_found() => None,
            Err(error) => return Err(error),
        };
        if let Some(key) = existing {
            return Ok(key.api_key);
        }
        let made: ApiKey = self
            .client
            .send_as(&signed_in.token, Method::POST, url, &())
            .await?;
        Ok(made.api_key)
    }
}
