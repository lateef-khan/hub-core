use reqwest::Method;
use secrecy::{ExposeSecret, SecretString};
use serde::{Deserialize, Serialize};

use crate::models::{ServiceLogin, User};
use crate::users::random_password;
use crate::{Error, OpenWebUiClient};

/// API keys and sign-in.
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

    /// The sign-in token of the account with this address and password. The socket needs it: an
    /// API key is not one. It stops working when the account's password changes, and the program
    /// that holds the password signs in again instead of keeping it.
    pub async fn sign_in(
        &self,
        email: &str,
        password: &SecretString,
    ) -> Result<SecretString, Error> {
        let url = self.client.url(&["api", "v1", "auths", "signin"]);
        let signed_in: SignedIn = self
            .client
            .send(
                Method::POST,
                url,
                &SignIn {
                    email,
                    password: password.expose_secret(),
                },
            )
            .await?;
        Ok(signed_in.token)
    }

    /// The API key and the password of `user`; the key is made when the user has none. Safe to run
    /// again: a key that exists is returned, not replaced.
    ///
    /// Open WebUI makes a key only for the user who is signed in, so this signs in as the account
    /// (the client's token must be an administrator's). `stored` is the password the last run
    /// returned: with it the account is signed in as it is, and its password is left alone, so a
    /// program that signed in with it stays signed in. Without it the account gets a new random
    /// password, which the caller must keep.
    pub async fn api_key(
        &self,
        user: &User,
        stored: Option<&SecretString>,
    ) -> Result<ServiceLogin, Error> {
        let password = match stored {
            Some(stored) => stored.clone(),
            None => {
                let password = random_password();
                self.client
                    .users()
                    .update(user, &user.name, &user.role, Some(&password))
                    .await?;
                password
            }
        };
        let token = self
            .sign_in(&user.email, &password)
            .await
            .map_err(|error| match (stored, &error) {
                (Some(_), Error::Api { .. }) => Error::Unexpected(format!(
                    "the stored password does not sign the account in ({error}); remove it and run again to give the account a new one"
                )),
                _ => error,
            })?;

        let url = self.client.url(&["api", "v1", "auths", "api_key"]);
        let existing: Option<ApiKey> = match self
            .client
            .send_as(&token, Method::GET, url.clone(), &())
            .await
        {
            Ok(key) => Some(key),
            Err(error) if error.is_not_found() => None,
            Err(error) => return Err(error),
        };
        if let Some(key) = existing {
            return Ok(ServiceLogin {
                api_key: key.api_key,
                password,
            });
        }
        let made: ApiKey = self.client.send_as(&token, Method::POST, url, &()).await?;
        Ok(ServiceLogin {
            api_key: made.api_key,
            password,
        })
    }
}
