//! ERPNext's REST API, as the program's own API user.

mod erp_error;
mod erp_user;

use std::time::Duration;

use chatwoot::Secret;
use reqwest::StatusCode;
use reqwest::header::{AUTHORIZATION, HeaderValue};
use serde::Deserialize;
use url::Url;

pub use erp_error::ErpError;
pub use erp_user::ErpUser;

#[derive(Debug, Clone)]
pub struct ErpClient {
    http: reqwest::Client,
    base: Url,
    api_key: String,
    api_secret: Secret,
}

#[derive(Deserialize)]
struct Envelope {
    data: UserDoc,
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
    pub fn new(base: Url, api_key: String, api_secret: Secret) -> Self {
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

    /// The user called `name`, which in ERPNext is the user's email. `None` when there is no
    /// such user.
    pub async fn user(&self, name: &str) -> Result<Option<ErpUser>, ErpError> {
        let mut url = self.base.clone();
        url.path_segments_mut()
            .expect("an ERPNext URL can hold a path")
            .pop_if_empty()
            .extend(["api", "resource", "User", name]);

        let mut token = HeaderValue::from_str(&format!(
            "token {}:{}",
            self.api_key,
            self.api_secret.expose()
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
        if status == StatusCode::NOT_FOUND {
            return Ok(None);
        }
        if !status.is_success() {
            return Err(ErpError::Api {
                status: status.as_u16(),
            });
        }
        let found: Envelope = serde_json::from_slice(&response.bytes().await?)?;
        Ok(Some(ErpUser {
            enabled: found.data.enabled == 1,
            roles: found.data.roles.into_iter().map(|row| row.role).collect(),
        }))
    }
}
