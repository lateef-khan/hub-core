use secrecy::{ExposeSecret, SecretString};
use std::time::{Duration, Instant};

use reqwest::header::{CONTENT_TYPE, HeaderValue};
use serde::Deserialize;
use tokio::sync::Mutex;
use url::{Url, form_urlencoded};

use crate::{Error, GoToCredentials};

/// A token this close to its end is swapped again before it is used.
const EXPIRY_MARGIN: Duration = Duration::from_secs(60);

/// GoTo tokens last an hour; used when the answer does not say.
const DEFAULT_LIFETIME_SECONDS: u64 = 3600;

#[derive(Debug, Clone)]
struct AccessToken {
    value: SecretString,
    expires_at: Instant,
    /// The scopes GoTo granted, or `None` when the answer did not say.
    scopes: Option<Vec<String>>,
}

#[derive(Deserialize)]
struct TokenAnswer {
    access_token: Option<String>,
    expires_in: Option<u64>,
    /// The granted scopes, separated by spaces. Not a secret.
    scope: Option<String>,
}

/// Swaps the Personal Access Token for an access token and keeps it until shortly before it
/// ends. The token lives in memory only.
#[derive(Debug)]
pub(crate) struct Auth {
    endpoint: Url,
    client_id: String,
    client_secret: SecretString,
    pat: SecretString,
    http: reqwest::Client,
    kept: Mutex<Option<AccessToken>>,
}

impl Auth {
    pub(crate) fn new(endpoint: Url, credentials: &GoToCredentials, http: reqwest::Client) -> Self {
        Self {
            endpoint,
            client_id: credentials.client_id.clone(),
            client_secret: credentials.client_secret.clone(),
            pat: credentials.pat.clone(),
            http,
            kept: Mutex::new(None),
        }
    }

    /// A token good for at least another minute. Callers that arrive during a swap wait for it
    /// and share its result, so the PAT is never swapped twice at once.
    pub(crate) async fn token(&self) -> Result<SecretString, Error> {
        Ok(self.current().await?.value)
    }

    /// The scopes of a token good for at least another minute, or `None` when GoTo's answer
    /// did not list them.
    pub(crate) async fn scopes(&self) -> Result<Option<Vec<String>>, Error> {
        Ok(self.current().await?.scopes)
    }

    async fn current(&self) -> Result<AccessToken, Error> {
        let mut kept = self.kept.lock().await;
        if let Some(token) = kept.as_ref()
            && token.expires_at > Instant::now() + EXPIRY_MARGIN
        {
            return Ok(token.clone());
        }
        let fresh = self.swap().await?;
        *kept = Some(fresh.clone());
        drop(kept);
        Ok(fresh)
    }

    /// Drops the kept token, so the next call swaps the PAT again.
    pub(crate) async fn invalidate(&self) {
        *self.kept.lock().await = None;
    }

    async fn swap(&self) -> Result<AccessToken, Error> {
        for (name, empty) in [
            ("client id", self.client_id.is_empty()),
            (
                "client secret",
                self.client_secret.expose_secret().is_empty(),
            ),
            ("personal access token", self.pat.expose_secret().is_empty()),
        ] {
            if empty {
                return Err(Error::MissingCredential(name));
            }
        }

        let body = form_urlencoded::Serializer::new(String::new())
            .append_pair("grant_type", "personal_access_token")
            .append_pair("pat", self.pat.expose_secret())
            .finish();
        let response = self
            .http
            .post(self.endpoint.clone())
            .basic_auth(&self.client_id, Some(self.client_secret.expose_secret()))
            .header(
                CONTENT_TYPE,
                HeaderValue::from_static("application/x-www-form-urlencoded"),
            )
            .body(body)
            .send()
            .await?;
        let status = response.status();
        let text = response.text().await?;
        if !status.is_success() {
            return Err(Error::Api {
                status: status.as_u16(),
                body: text,
            });
        }

        let answer: TokenAnswer = serde_json::from_str(&text)?;
        let value = answer
            .access_token
            .filter(|token| !token.is_empty())
            .ok_or(Error::NoAccessToken)?;
        let lifetime = answer.expires_in.unwrap_or(DEFAULT_LIFETIME_SECONDS);
        Ok(AccessToken {
            value: SecretString::from(value),
            expires_at: Instant::now() + Duration::from_secs(lifetime),
            scopes: answer
                .scope
                .map(|scope| scope.split_whitespace().map(str::to_owned).collect()),
        })
    }
}
