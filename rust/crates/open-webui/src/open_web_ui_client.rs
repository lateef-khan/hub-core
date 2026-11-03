use secrecy::{ExposeSecret, SecretString};
use std::sync::Arc;
use std::time::Duration;

use reqwest::Method;
use reqwest::header::{AUTHORIZATION, CONTENT_TYPE, HeaderValue};
use reqwest_middleware::{ClientBuilder, ClientWithMiddleware};
use reqwest_retry::{RetryTransientMiddleware, policies::ExponentialBackoff};
use serde::{Serialize, de::DeserializeOwned};
use tokio::sync::Mutex;
use url::Url;

use crate::socket::Socket;
use crate::{
    AdminSettings, Auths, Chats, Completions, Error, Functions, Groups, Models, OpenAiConnections,
    Skills, TerminalServers, ToolServers, Users,
};

/// The client for one Open WebUI server. Cloning is cheap and shares the connections and the
/// socket.
///
/// Reads are tried again on a connection error or a 5xx; writes are sent once, so a chat
/// message is never posted twice because an answer was lost.
#[derive(Debug, Clone)]
pub struct OpenWebUiClient {
    base: Url,
    socket_base: Url,
    token: SecretString,
    /// The account's address and password, when the socket must sign in as it.
    socket_login: Option<(String, SecretString)>,
    /// Gives the W3C `traceparent` of the caller's current span, or none. Sent with a completion
    /// request, so Open WebUI's own trace joins the caller's.
    trace_context: Option<fn() -> Option<String>>,
    reads: ClientWithMiddleware,
    writes: ClientWithMiddleware,
    socket: Arc<Mutex<Option<Arc<Socket>>>>,
}

impl OpenWebUiClient {
    /// `token` is an API key (`sk-...`) or the sign-in token of the user the calls act as. The socket
    /// needs a sign-in token: with an API key, give the account's password too ([`Self::with_socket_login`]).
    ///
    /// # Panics
    ///
    /// When the TLS backend cannot start, which no caller can recover from.
    pub fn new(base: Url, token: SecretString) -> Self {
        let http = reqwest::Client::builder()
            .timeout(Duration::from_secs(30))
            .build()
            .expect("the HTTP client starts");
        let backoff = ExponentialBackoff::builder()
            .retry_bounds(Duration::from_millis(200), Duration::from_secs(5))
            .build_with_max_retries(3);
        Self {
            socket_base: base.clone(),
            base,
            token,
            socket_login: None,
            trace_context: None,
            reads: ClientBuilder::new(http.clone())
                .with(RetryTransientMiddleware::new_with_policy(backoff))
                .build(),
            writes: ClientBuilder::new(http).build(),
            socket: Arc::new(Mutex::new(None)),
        }
    }

    /// Opens the socket at another address than the REST API, for a deployment that routes
    /// the two apart. By default both use the base address.
    #[must_use]
    pub fn with_socket_base(mut self, socket_base: Url) -> Self {
        self.socket_base = socket_base;
        self
    }

    /// Has the socket sign in as the account `email` with `password` each time it connects,
    /// instead of presenting `token`. An API key is not a sign-in token: Open WebUI takes a
    /// socket that presents one but sends it nothing. The sign-in token is not kept.
    #[must_use]
    pub fn with_socket_login(mut self, email: impl Into<String>, password: SecretString) -> Self {
        self.socket_login = Some((email.into(), password));
        self
    }

    /// Sends the `traceparent` that `current` gives with each completion request, so the trace
    /// Open WebUI makes for the request is a child of the caller's span. `current` is asked in
    /// the task that asks, and gives none when no span is current.
    #[must_use]
    pub fn with_trace_context(mut self, current: fn() -> Option<String>) -> Self {
        self.trace_context = Some(current);
        self
    }

    /// The `traceparent` to send with a request now.
    pub(crate) fn traceparent(&self) -> Option<String> {
        self.trace_context.and_then(|current| current())
    }

    /// Opens the socket if it is not open, and fails when Open WebUI does not take it as a
    /// signed-in user's. Run it at start, so a wrong password shows at once and not as an answer
    /// that never comes.
    pub async fn check_socket(&self) -> Result<(), Error> {
        self.socket().await.map(drop)
    }

    pub fn chats(&self) -> Chats<'_> {
        Chats::new(self)
    }

    pub fn completions(&self) -> Completions<'_> {
        Completions::new(self)
    }

    pub fn models(&self) -> Models<'_> {
        Models::new(self)
    }

    pub fn openai_connections(&self) -> OpenAiConnections<'_> {
        OpenAiConnections::new(self)
    }

    pub fn groups(&self) -> Groups<'_> {
        Groups::new(self)
    }

    pub fn users(&self) -> Users<'_> {
        Users::new(self)
    }

    pub fn tool_servers(&self) -> ToolServers<'_> {
        ToolServers::new(self)
    }

    pub fn terminal_servers(&self) -> TerminalServers<'_> {
        TerminalServers::new(self)
    }

    pub fn functions(&self) -> Functions<'_> {
        Functions::new(self)
    }

    pub fn skills(&self) -> Skills<'_> {
        Skills::new(self)
    }

    pub fn admin_settings(&self) -> AdminSettings<'_> {
        AdminSettings::new(self)
    }

    pub fn auths(&self) -> Auths<'_> {
        Auths::new(self)
    }

    /// `base/segment/segment/...`, each segment escaped. An empty last segment gives a trailing
    /// slash.
    pub(crate) fn url(&self, segments: &[&str]) -> Url {
        let mut url = self.base.clone();
        if let Ok(mut path) = url.path_segments_mut() {
            path.pop_if_empty().extend(segments);
        }
        url
    }

    pub(crate) async fn get<T: DeserializeOwned>(&self, url: Url) -> Result<T, Error> {
        self.send(Method::GET, url, &()).await
    }

    /// Like [`Self::get`], but `None` when Open WebUI says the thing is not there.
    pub(crate) async fn get_optional<T: DeserializeOwned>(
        &self,
        url: Url,
    ) -> Result<Option<T>, Error> {
        match self.get(url).await {
            Ok(found) => Ok(Some(found)),
            Err(error) if error.is_not_found() => Ok(None),
            Err(error) => Err(error),
        }
    }

    /// Sends `body` as JSON (nothing when it serializes to null, as `&()` does) and reads
    /// the answer as `T`.
    pub(crate) async fn send<T: DeserializeOwned>(
        &self,
        method: Method,
        url: Url,
        body: &impl Serialize,
    ) -> Result<T, Error> {
        self.send_as(&self.token, method, url, body).await
    }

    /// Like [`Self::send`], carrying another user's token.
    pub(crate) async fn send_as<T: DeserializeOwned>(
        &self,
        token: &SecretString,
        method: Method,
        url: Url,
        body: &impl Serialize,
    ) -> Result<T, Error> {
        let text = self.execute(token, method, url, body, None).await?;
        Ok(serde_json::from_str(&text)?)
    }

    /// Like [`Self::send`] for calls whose answer is not used.
    pub(crate) async fn send_unit(
        &self,
        method: Method,
        url: Url,
        body: &impl Serialize,
    ) -> Result<(), Error> {
        self.execute(&self.token, method, url, body, None)
            .await
            .map(drop)
    }

    /// Like [`Self::send_unit`], carrying `traceparent` (W3C Trace Context) when there is one.
    pub(crate) async fn send_unit_traced(
        &self,
        method: Method,
        url: Url,
        body: &impl Serialize,
        traceparent: Option<String>,
    ) -> Result<(), Error> {
        self.execute(&self.token, method, url, body, traceparent)
            .await
            .map(drop)
    }

    async fn execute(
        &self,
        token: &SecretString,
        method: Method,
        url: Url,
        body: &impl Serialize,
        traceparent: Option<String>,
    ) -> Result<String, Error> {
        let mut value = HeaderValue::from_str(&format!("Bearer {}", token.expose_secret()))
            .map_err(|_| Error::InvalidToken)?;
        value.set_sensitive(true);

        let client = if method == Method::GET {
            &self.reads
        } else {
            &self.writes
        };
        let mut request = client.request(method, url).header(AUTHORIZATION, value);
        if let Some(traceparent) = traceparent {
            request = request.header("traceparent", traceparent);
        }
        let body = serde_json::to_string(body)?;
        if body != "null" {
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

    /// The open socket; a new one when there is none or the last one dropped.
    pub(crate) async fn socket(&self) -> Result<Arc<Socket>, Error> {
        let mut slot = self.socket.lock().await;
        if let Some(socket) = slot.as_ref().filter(|socket| !socket.is_closed()) {
            return Ok(socket.clone());
        }
        let token = match &self.socket_login {
            Some((email, password)) => self.auths().sign_in(email, password).await?,
            None => self.token.clone(),
        };
        let socket = Arc::new(Socket::connect(&self.socket_base, &token).await?);
        *slot = Some(socket.clone());
        drop(slot);
        Ok(socket)
    }
}
