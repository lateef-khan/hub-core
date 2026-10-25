//! ERPNext's REST API, as the program's own API user.

mod erp_error;
mod erp_user;

use secrecy::{ExposeSecret, SecretString};
use std::time::Duration;

use reqwest::header::{AUTHORIZATION, HeaderValue};
use serde::de::DeserializeOwned;
use serde::{Deserialize, Serialize};
use url::Url;

pub use erp_error::ErpError;
pub use erp_user::ErpUser;

#[derive(Debug, Clone)]
pub struct ErpClient {
    http: reqwest::Client,
    base: Url,
    api_key: String,
    api_secret: SecretString,
}

/// One ERPNext filter, `[field, operator, value]`, which serializes as a JSON array.
#[derive(Serialize)]
struct Filter<'a>(&'a str, &'a str, &'a str);

#[derive(Deserialize)]
struct Envelope<T> {
    data: T,
}

#[derive(Deserialize)]
struct NameRow {
    name: String,
}

#[derive(Deserialize)]
struct UserDoc {
    #[serde(default)]
    enabled: u8,
    #[serde(default)]
    roles: Vec<RoleRow>,
}

#[derive(Deserialize)]
struct RoleRow {
    role: String,
}

impl ErpClient {
    /// # Panics
    ///
    /// When the TLS backend cannot start, which no caller can recover from.
    pub fn new(base: Url, api_key: String, api_secret: SecretString) -> Self {
        Self {
            http: reqwest::Client::builder()
                .timeout(Duration::from_secs(30))
                .build()
                .expect("the HTTP client starts"),
            base,
            api_key,
            api_secret,
        }
    }

    /// The user whose email is `email`. `None` when there is no such user. The email is looked
    /// up rather than used as the user's name, because ERPNext keeps the first name a user got:
    /// `Administrator`, or the old address of a user whose email was changed.
    pub async fn user(&self, email: &str) -> Result<Option<ErpUser>, ErpError> {
        let mut url = self.url(&["api", "resource", "User"]);
        url.query_pairs_mut()
            .append_pair(
                "filters",
                &serde_json::to_string(&[Filter("email", "=", email)])?,
            )
            .append_pair("fields", r#"["name"]"#);
        let found: Envelope<Vec<NameRow>> = self.get(url).await?;
        let Some(row) = found.data.into_iter().next() else {
            return Ok(None);
        };

        let url = self.url(&["api", "resource", "User", &row.name]);
        let found: Envelope<UserDoc> = self.get(url).await?;
        Ok(Some(ErpUser {
            enabled: found.data.enabled == 1,
            roles: found.data.roles.into_iter().map(|row| row.role).collect(),
        }))
    }

    fn url(&self, segments: &[&str]) -> Url {
        let mut url = self.base.clone();
        url.path_segments_mut()
            .expect("an ERPNext URL can hold a path")
            .pop_if_empty()
            .extend(segments);
        url
    }

    async fn get<T: DeserializeOwned>(&self, url: Url) -> Result<T, ErpError> {
        let mut token = HeaderValue::from_str(&format!(
            "token {}:{}",
            self.api_key,
            self.api_secret.expose_secret()
        ))
        .expect("an API key and secret are header text");
        token.set_sensitive(true);

        let response = self
            .http
            .get(url)
            .header(AUTHORIZATION, token)
            .send()
            .await?;
        let status = response.status();
        if !status.is_success() {
            return Err(ErpError::Api {
                status: status.as_u16(),
            });
        }
        Ok(serde_json::from_slice(&response.bytes().await?)?)
    }
}
