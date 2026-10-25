use secrecy::{ExposeSecret, SecretString};
use std::time::Duration;

use reqwest::header::{CONTENT_TYPE, HeaderValue};
use reqwest::{Method, header::HeaderName};
use reqwest_middleware::{ClientBuilder, ClientWithMiddleware};
use reqwest_retry::{RetryTransientMiddleware, policies::ExponentialBackoff};
use serde::{Serialize, de::DeserializeOwned};
use url::Url;

use crate::client::Auth;
use crate::{
    AccountUsers, AgentBots, Contacts, Conversations, CustomAttributeDefinitions, Error, Inboxes,
    Messages, NotificationSettings, Platform, Profile, Teams,
};

const TOKEN_HEADER: HeaderName = HeaderName::from_static("api_access_token");

/// The client for one Chatwoot account. Cloning is cheap and shares the connections.
///
/// Reads are tried again on a connection error or a 5xx; writes are sent once, so a message
/// is never posted twice because an answer was lost.
#[derive(Debug, Clone)]
pub struct ChatwootClient {
    base: Url,
    account_id: u64,
    user_token: SecretString,
    platform_token: Option<SecretString>,
    reads: ClientWithMiddleware,
    writes: ClientWithMiddleware,
}

impl ChatwootClient {
    /// `user_token` is the access token of the user or bot the calls act as.
    /// `platform_token` is needed only for [`ChatwootClient::platform`].
    ///
    /// # Panics
    ///
    /// When the TLS backend cannot start, which no caller can recover from.
    pub fn new(
        base: Url,
        account_id: u64,
        user_token: SecretString,
        platform_token: Option<SecretString>,
    ) -> Self {
        let http = reqwest::Client::builder()
            .timeout(Duration::from_secs(30))
            .build()
            .expect("the HTTP client starts");
        let backoff = ExponentialBackoff::builder()
            .retry_bounds(Duration::from_millis(200), Duration::from_secs(5))
            .build_with_max_retries(3);
        Self {
            base,
            account_id,
            user_token,
            platform_token,
            reads: ClientBuilder::new(http.clone())
                .with(RetryTransientMiddleware::new_with_policy(backoff))
                .build(),
            writes: ClientBuilder::new(http).build(),
        }
    }

    pub fn contacts(&self) -> Contacts<'_> {
        Contacts::new(self)
    }

    pub fn conversations(&self) -> Conversations<'_> {
        Conversations::new(self)
    }

    pub fn custom_attribute_definitions(&self) -> CustomAttributeDefinitions<'_> {
        CustomAttributeDefinitions::new(self)
    }

    pub fn messages(&self) -> Messages<'_> {
        Messages::new(self)
    }

    pub fn teams(&self) -> Teams<'_> {
        Teams::new(self)
    }

    pub fn inboxes(&self) -> Inboxes<'_> {
        Inboxes::new(self)
    }

    pub fn account_users(&self) -> AccountUsers<'_> {
        AccountUsers::new(self)
    }

    pub fn agent_bots(&self) -> AgentBots<'_> {
        AgentBots::new(self)
    }

    pub fn platform(&self) -> Platform<'_> {
        Platform::new(self)
    }

    pub fn notification_settings(&self) -> NotificationSettings<'_> {
        NotificationSettings::new(self)
    }

    /// The same Chatwoot, acting as another user with that user's own token. The platform
    /// token is not carried over.
    pub fn acting_as(&self, user_token: SecretString) -> Self {
        Self {
            user_token,
            platform_token: None,
            ..self.clone()
        }
    }

    pub fn profile(&self) -> Profile<'_> {
        Profile::new(self)
    }

    pub(crate) fn account_id(&self) -> u64 {
        self.account_id
    }

    /// `/api/v1/accounts/{id}/{route}`
    pub(crate) fn account_url(&self, route: &str) -> Url {
        self.url(&format!("api/v1/accounts/{}/{route}", self.account_id))
    }

    /// `/api/v1/{route}`, for what belongs to the signed-in user and not to an account.
    pub(crate) fn user_url(&self, route: &str) -> Url {
        self.url(&format!("api/v1/{route}"))
    }

    /// `/platform/api/v1/{route}`
    pub(crate) fn platform_url(&self, route: &str) -> Url {
        self.url(&format!("platform/api/v1/{route}"))
    }

    fn url(&self, route: &str) -> Url {
        let mut url = self.base.clone();
        let root = url.path().trim_end_matches('/').to_owned();
        url.set_path(&format!("{root}/{route}"));
        url
    }

    pub(crate) async fn get<T: DeserializeOwned>(&self, url: Url, auth: Auth) -> Result<T, Error> {
        self.send(Method::GET, url, auth, &()).await
    }

    /// Sends `body` as JSON (nothing when it serializes to null, as `&()` does) and reads
    /// the answer as `T`.
    pub(crate) async fn send<T: DeserializeOwned>(
        &self,
        method: Method,
        url: Url,
        auth: Auth,
        body: &impl Serialize,
    ) -> Result<T, Error> {
        let text = self.execute(method, url, auth, body).await?;
        Ok(serde_json::from_str(&text)?)
    }

    /// Like [`Self::send`] for calls whose answer is not used.
    pub(crate) async fn send_unit(
        &self,
        method: Method,
        url: Url,
        auth: Auth,
        body: &impl Serialize,
    ) -> Result<(), Error> {
        self.execute(method, url, auth, body).await.map(drop)
    }

    async fn execute(
        &self,
        method: Method,
        url: Url,
        auth: Auth,
        body: &impl Serialize,
    ) -> Result<String, Error> {
        let token = match auth {
            Auth::User => &self.user_token,
            Auth::Platform => self
                .platform_token
                .as_ref()
                .ok_or(Error::MissingPlatformToken)?,
        };
        let mut value =
            HeaderValue::from_str(token.expose_secret()).map_err(|_| Error::InvalidToken)?;
        value.set_sensitive(true);

        let client = if method == Method::GET {
            &self.reads
        } else {
            &self.writes
        };
        let mut request = client.request(method, url).header(TOKEN_HEADER, value);
        let body = serde_json::to_vec(body)?;
        if body != b"null" {
            request = request.header(CONTENT_TYPE, "application/json").body(body);
        }

        let response = request.send().await?;
        let status = response.status();
        let text = response.text().await?;
        if status.is_success() {
            Ok(text)
        } else {
            Err(Error::Api {
                status: status.as_u16(),
                body: text,
            })
        }
    }
}
