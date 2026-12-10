use secrecy::ExposeSecret;
use std::sync::Arc;
use std::time::Duration;

use reqwest::header::HeaderValue;
use reqwest::{Method, StatusCode};
use reqwest_middleware::{ClientBuilder, ClientWithMiddleware};
use reqwest_retry::{RetryTransientMiddleware, policies::ExponentialBackoff};
use serde::Serialize;
use serde::de::DeserializeOwned;
use url::Url;

use crate::auth::Auth;
use crate::client::{Host, MAX_PAGES};
use crate::page::Page;
use crate::utils::json;
use crate::{
    CallReports, Channels, ContactCenter, Endpoints, Error, GoToCredentials, Subscriptions, Users,
    VoiceAdmin, WebCalls,
};

/// The client for one GoTo account. Cloning is cheap and shares the connections and the token.
///
/// Reads are tried again on a connection error or a 5xx; writes are sent once, so a transfer or
/// a subscription is never repeated because an answer was lost.
#[derive(Debug, Clone)]
pub struct GoToClient {
    endpoints: Endpoints,
    account_key: Option<String>,
    auth: Arc<Auth>,
    reads: ClientWithMiddleware,
    writes: ClientWithMiddleware,
}

impl GoToClient {
    /// A client for GoTo's own hosts.
    pub fn new(credentials: GoToCredentials) -> Self {
        Self::with_endpoints(credentials, Endpoints::default())
    }

    /// A client for other hosts, such as a stand-in server in a test.
    ///
    /// # Panics
    ///
    /// When the TLS backend cannot start, which no caller can recover from.
    pub fn with_endpoints(credentials: GoToCredentials, endpoints: Endpoints) -> Self {
        let http = reqwest::Client::builder()
            .timeout(Duration::from_secs(30))
            .build()
            .expect("the HTTP client starts");
        let backoff = ExponentialBackoff::builder()
            .retry_bounds(Duration::from_millis(200), Duration::from_secs(5))
            .build_with_max_retries(3);
        Self {
            auth: Arc::new(Auth::new(
                endpoints.token.clone(),
                &credentials,
                http.clone(),
            )),
            endpoints,
            account_key: credentials.account_key.filter(|key| !key.trim().is_empty()),
            reads: ClientBuilder::new(http.clone())
                .with(RetryTransientMiddleware::new_with_policy(backoff))
                .build(),
            writes: ClientBuilder::new(http).build(),
        }
    }

    pub fn web_calls(&self) -> WebCalls<'_> {
        WebCalls::new(self)
    }

    pub fn voice_admin(&self) -> VoiceAdmin<'_> {
        VoiceAdmin::new(self)
    }

    pub fn channels(&self) -> Channels<'_> {
        Channels::new(self)
    }

    pub fn subscriptions(&self) -> Subscriptions<'_> {
        Subscriptions::new(self)
    }

    pub fn call_reports(&self) -> CallReports<'_> {
        CallReports::new(self)
    }

    pub fn users(&self) -> Users<'_> {
        Users::new(self)
    }

    pub fn contact_center(&self) -> ContactCenter<'_> {
        ContactCenter::new(self)
    }

    /// The scopes GoTo granted the key, as its token answer lists them; `None` when the answer
    /// did not list them. Swaps the key for a token first when none is kept.
    pub async fn granted_scopes(&self) -> Result<Option<Vec<String>>, Error> {
        self.auth.scopes().await
    }

    pub(crate) fn account_key(&self) -> Result<&str, Error> {
        self.account_key.as_deref().ok_or(Error::MissingAccountKey)
    }

    /// The URL of `segments` on `host`. Each segment is escaped, so an id with a slash in it
    /// stays one segment.
    pub(crate) fn url(&self, host: Host, segments: &[&str]) -> Url {
        let mut url = match host {
            Host::Api => self.endpoints.api.clone(),
            Host::Admin => self.endpoints.admin.clone(),
            Host::WebCalls => self.endpoints.web_calls.clone(),
        };
        url.path_segments_mut()
            .expect("a GoTo host URL can hold a path")
            .pop_if_empty()
            .extend(segments);
        url
    }

    /// GET, and the answer read into `T`.
    pub(crate) async fn get<T: DeserializeOwned>(&self, url: Url) -> Result<T, Error> {
        json::parse(&self.get_text(url).await?)
    }

    /// GET, and the answer as GoTo sent it.
    pub(crate) async fn get_text(&self, url: Url) -> Result<String, Error> {
        self.execute(&self.reads, Method::GET, url, None::<&()>, None)
            .await
    }

    /// A POST that only reads, and the answer read into `T`. Sent once: the reports that read
    /// this way allow about ten requests a minute, and a quick retry would spend them.
    pub(crate) async fn post_read<B: Serialize + ?Sized, T: DeserializeOwned>(
        &self,
        url: Url,
        body: &B,
    ) -> Result<T, Error> {
        json::parse(&self.write(Method::POST, url, Some(body), None).await?)
    }

    /// Every item of a GoTo list that pages with `pageMarker`, all pages.
    pub(crate) async fn all_items<T: DeserializeOwned>(
        &self,
        first_page: Url,
    ) -> Result<Vec<T>, Error> {
        let mut all = Vec::new();
        let mut marker: Option<String> = None;
        for _ in 0..MAX_PAGES {
            let mut url = first_page.clone();
            if let Some(marker) = &marker {
                url.query_pairs_mut().append_pair("pageMarker", marker);
            }
            let page: Page<T> = self.get(url).await?;
            marker = page.next_page_marker().map(str::to_owned);
            all.extend(page.items);
            if marker.is_none() {
                return Ok(all);
            }
        }
        Err(Error::TooManyPages(MAX_PAGES))
    }

    /// Sends one write and returns the body GoTo answered with, which may be empty.
    pub(crate) async fn write<B: Serialize + ?Sized>(
        &self,
        method: Method,
        url: Url,
        body: Option<&B>,
        timeout: Option<Duration>,
    ) -> Result<String, Error> {
        self.execute(&self.writes, method, url, body, timeout).await
    }

    async fn execute<B: Serialize + ?Sized>(
        &self,
        client: &ClientWithMiddleware,
        method: Method,
        url: Url,
        body: Option<&B>,
        timeout: Option<Duration>,
    ) -> Result<String, Error> {
        let token = self.auth.token().await?;
        let mut bearer = HeaderValue::from_str(&format!("Bearer {}", token.expose_secret()))
            .map_err(|_| Error::InvalidToken)?;
        bearer.set_sensitive(true);

        let mut request = client
            .request(method, url)
            .header(reqwest::header::AUTHORIZATION, bearer);
        if let Some(body) = body {
            request = request.json(body);
        }
        if let Some(timeout) = timeout {
            request = request.timeout(timeout);
        }

        let response = request.send().await?;
        let status = response.status();
        let text = response.text().await?;
        if status.is_success() {
            return Ok(text);
        }
        if status == StatusCode::UNAUTHORIZED {
            self.auth.invalidate().await;
        }
        Err(Error::Api {
            status: status.as_u16(),
            body: text,
        })
    }
}
