use std::time::Duration;

use reqwest::header::{AUTHORIZATION, HeaderValue};
use reqwest::{Method, RequestBuilder, Response};
use serde::de::DeserializeOwned;
use url::Url;

use crate::run_key::RunNote;
use crate::{Agents, Error, RunKey, Sessions, Workflows};

/// How long a call that is not a run may take.
const CALL_TIMEOUT: Duration = Duration::from_secs(30);

/// How long a run's event stream may stay quiet. The run's own wait bounds it as a whole.
const QUIET_TIMEOUT: Duration = Duration::from_secs(120);

/// The client for the Hub's AgentOS. Cloning is cheap and shares the connections.
///
/// Every call signs a new run note with the program's [`RunKey`], for the one agent or workflow
/// it calls and for no longer than the call needs. Nothing is tried again: a run is never
/// started twice because an answer was lost.
#[derive(Debug, Clone)]
pub struct AgnoClient {
    base: Url,
    key: RunKey,
    /// Gives the W3C `traceparent` of the caller's current span, or none. Sent with a run, so
    /// Agno's own trace joins the caller's.
    trace_context: Option<fn() -> Option<String>>,
    http: reqwest::Client,
}

impl AgnoClient {
    /// # Panics
    ///
    /// When the TLS backend cannot start, which no caller can recover from.
    pub fn new(base: Url, key: RunKey) -> Self {
        let http = reqwest::Client::builder()
            .connect_timeout(Duration::from_secs(10))
            .read_timeout(QUIET_TIMEOUT)
            .build()
            .expect("the HTTP client starts");
        Self {
            base,
            key,
            trace_context: None,
            http,
        }
    }

    /// Sends the `traceparent` that `current` gives with each run, so the trace Agno makes for
    /// the run is a child of the caller's span. `current` is asked in the task that runs, and
    /// gives none when no span is current.
    #[must_use]
    pub fn with_trace_context(mut self, current: fn() -> Option<String>) -> Self {
        self.trace_context = Some(current);
        self
    }

    pub fn agents(&self) -> Agents<'_> {
        Agents::new(self)
    }

    pub fn workflows(&self) -> Workflows<'_> {
        Workflows::new(self)
    }

    pub fn sessions(&self) -> Sessions<'_> {
        Sessions::new(self)
    }

    /// `base/segment/segment/...`, each segment escaped.
    pub(crate) fn url(&self, segments: &[&str]) -> Url {
        let mut url = self.base.clone();
        if let Ok(mut path) = url.path_segments_mut() {
            path.pop_if_empty().extend(segments);
        }
        url
    }

    /// Starts a run: posts `form` with `note` and the caller's `traceparent`, and gives the
    /// answer once its status is a success, its event stream still to read.
    pub(crate) async fn start_run(
        &self,
        url: Url,
        note: &RunNote<'_>,
        form: &[(&str, &str)],
    ) -> Result<Response, Error> {
        let mut request = self.signed(Method::POST, url, note)?.form(form);
        if let Some(traceparent) = self.trace_context.and_then(|current| current()) {
            request = request.header("traceparent", traceparent);
        }
        checked(request.send().await?).await
    }

    /// Sends a call whose answer is not used, with `query` on the URL.
    pub(crate) async fn send_unit(
        &self,
        method: Method,
        url: Url,
        note: &RunNote<'_>,
        query: &[(&str, &str)],
    ) -> Result<(), Error> {
        let request = self
            .signed(method, url, note)?
            .query(query)
            .timeout(CALL_TIMEOUT);
        checked(request.send().await?).await.map(drop)
    }

    /// Gets the JSON answer of `url` with `query` on it.
    pub(crate) async fn get_json<T: DeserializeOwned>(
        &self,
        url: Url,
        note: &RunNote<'_>,
        query: &[(&str, &str)],
    ) -> Result<T, Error> {
        let request = self
            .signed(Method::GET, url, note)?
            .query(query)
            .timeout(CALL_TIMEOUT);
        let body = checked(request.send().await?).await?.text().await?;
        Ok(serde_json::from_str(&body)?)
    }

    fn signed(
        &self,
        method: Method,
        url: Url,
        note: &RunNote<'_>,
    ) -> Result<RequestBuilder, Error> {
        let mut value = HeaderValue::from_str(&format!("Bearer {}", self.key.sign(note)?))
            .map_err(|error| Error::InvalidKey(error.to_string()))?;
        value.set_sensitive(true);
        Ok(self.http.request(method, url).header(AUTHORIZATION, value))
    }
}

async fn checked(response: Response) -> Result<Response, Error> {
    let status = response.status();
    if status.is_success() {
        return Ok(response);
    }
    Err(Error::Api {
        status: status.as_u16(),
        body: response.text().await?,
    })
}
