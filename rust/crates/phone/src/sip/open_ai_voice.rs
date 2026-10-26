use secrecy::{ExposeSecret, SecretString};
use std::time::Duration;

use async_trait::async_trait;
use serde::Serialize;
use url::Url;

use super::SipError;
use crate::live::{Connection, SessionConfig, connect};
use crate::voice_provider::VoiceProvider;

const LIVE_SESSIONS: &str = "https://api.openai.com/v1/live/sessions";

#[derive(Serialize)]
struct Accept {
    session: SessionConfig,
}

/// A hang-up has no options; the API takes an empty object.
#[derive(Serialize)]
struct HangUp {}

#[derive(Serialize)]
struct Refer<'a> {
    target_uri: &'a str,
}

/// The live API of OpenAI.
#[derive(Debug, Clone)]
pub struct OpenAiVoice {
    http: reqwest::Client,
    key: SecretString,
    base: Url,
}

impl OpenAiVoice {
    /// # Panics
    ///
    /// When the TLS backend cannot start, which no caller can recover from.
    pub fn new(key: SecretString) -> Self {
        Self::at(
            key,
            LIVE_SESSIONS
                .parse()
                .expect("the live API address is valid"),
        )
    }

    /// Another address than OpenAI's, such as a stand-in server in a test.
    ///
    /// # Panics
    ///
    /// When the TLS backend cannot start, which no caller can recover from.
    pub fn at(key: SecretString, base: Url) -> Self {
        Self {
            http: reqwest::Client::builder()
                .timeout(Duration::from_secs(15))
                .build()
                .expect("the HTTP client starts"),
            key,
            base,
        }
    }

    fn url(&self, call_id: &str, action: &str) -> Url {
        let mut url = self.base.clone();
        if let Ok(mut path) = url.path_segments_mut() {
            path.pop_if_empty().extend([call_id, action]);
        }
        url
    }

    async fn post(
        &self,
        call_id: &str,
        action: &str,
        body: &impl Serialize,
    ) -> Result<(), SipError> {
        let response = self
            .http
            .post(self.url(call_id, action))
            .bearer_auth(self.key.expose_secret())
            .json(body)
            .send()
            .await?;
        let status = response.status();
        if status.is_success() {
            return Ok(());
        }
        Err(SipError::Api {
            status: status.as_u16(),
            body: response.text().await.unwrap_or_default(),
        })
    }
}

#[async_trait]
impl VoiceProvider for OpenAiVoice {
    async fn accept(&self, call_id: &str, instructions: &str) -> Result<(), SipError> {
        let session = Accept {
            session: SessionConfig::new(instructions),
        };
        self.post(call_id, "accept", &session).await
    }

    async fn attach(&self, call_id: &str) -> Result<Connection, SipError> {
        let mut url = self.url(call_id, "attach");
        let scheme = if url.scheme() == "http" { "ws" } else { "wss" };
        let _ = url.set_scheme(scheme);
        Ok(connect(url.as_str(), self.key.expose_secret()).await?)
    }

    async fn hang_up(&self, call_id: &str) -> Result<(), SipError> {
        self.post(call_id, "hangup", &HangUp {}).await
    }

    async fn refer(&self, call_id: &str, target_uri: &str) -> Result<(), SipError> {
        self.post(call_id, "refer", &Refer { target_uri }).await
    }
}
