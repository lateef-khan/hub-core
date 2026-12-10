mod event_data;
mod kind;
mod run_event;
mod step_result;
mod tool_call;
mod utils;

use std::collections::HashSet;
use std::time::Duration;

use eventsource_stream::Eventsource;
use futures_util::StreamExt;
use reqwest::{Method, Response};
use tokio::sync::mpsc::UnboundedSender;

use crate::models::{Answer, RunOptions, Session, ToolStarted};
use crate::run_key::RunNote;
use crate::{AgnoClient, Error};
pub(crate) use kind::Kind;
use run_event::RunEvent;
use utils::event::parse;

/// How much longer than the run's wait its note is good for, so a cancel at the wait's end is
/// still signed in.
const NOTE_SPARE: Duration = Duration::from_secs(60);

/// How long a note for a cancel is good for.
const CANCEL_NOTE_LIFETIME: Duration = Duration::from_secs(60);

/// The runs of an agent or of a workflow: what [`crate::Agents`] and [`crate::Workflows`] share.
#[derive(Debug, Clone, Copy)]
pub(crate) struct Runs<'a> {
    client: &'a AgnoClient,
    kind: Kind,
}

impl<'a> Runs<'a> {
    pub(crate) fn new(client: &'a AgnoClient, kind: Kind) -> Self {
        Self { client, kind }
    }

    /// Runs `id` with `message` in `session`, reads its event stream and gives the answer.
    /// When `wait` runs out first, the run waits for a person, or the caller drops the future
    /// before the run ends, the run is cancelled.
    pub(crate) async fn run(
        &self,
        id: &str,
        session: &Session,
        message: &str,
        options: RunOptions<'_>,
        progress: Option<UnboundedSender<ToolStarted>>,
        wait: Duration,
    ) -> Result<Answer, Error> {
        let note = RunNote::new(
            &session.user,
            Some(id),
            vec![self.kind.run_scope(id)],
            wait + NOTE_SPARE,
        );
        let metadata = options.metadata.map(serde_json::to_string).transpose()?;
        let mut form = vec![
            ("message", message),
            ("stream", "true"),
            ("session_id", session.id.as_str()),
            ("user_id", session.user.as_str()),
        ];
        if let Some(metadata) = &metadata {
            form.push(("metadata", metadata));
        }
        let url = self.client.url(&[self.kind.segment(), id, "runs"]);

        let mut unfinished = Unfinished {
            client: self.client.clone(),
            kind: self.kind,
            id: id.to_owned(),
            session: session.clone(),
            run_id: None,
        };
        let listening = async {
            let response = self.client.start_run(url, &note, &form).await?;
            self.listen(response, &mut unfinished.run_id, progress.as_ref())
                .await
        };
        let outcome = tokio::time::timeout(wait, listening)
            .await
            .unwrap_or(Err(Error::Timeout));

        let run_id = unfinished.run_id.take();
        if matches!(outcome, Err(Error::Timeout | Error::Paused))
            && let Some(run_id) = &run_id
        {
            let _ = self.cancel(id, session, run_id).await;
        }
        outcome
    }

    /// Asks Agno to stop the run `run_id` of `id` in `session`. An agent stops at its next model
    /// turn; a workflow's code step runs to its end.
    pub(crate) async fn cancel(
        &self,
        id: &str,
        session: &Session,
        run_id: &str,
    ) -> Result<(), Error> {
        let note = RunNote::new(
            &session.user,
            Some(id),
            vec![self.kind.run_scope(id)],
            CANCEL_NOTE_LIFETIME,
        );
        let url = self
            .client
            .url(&[self.kind.segment(), id, "runs", run_id, "cancel"]);
        self.client
            .send_unit(Method::POST, url, &note, &[("session_id", &session.id)])
            .await
    }

    async fn listen(
        &self,
        response: Response,
        run_id: &mut Option<String>,
        progress: Option<&UnboundedSender<ToolStarted>>,
    ) -> Result<Answer, Error> {
        let mut events = response.bytes_stream().eventsource();
        let mut started = HashSet::new();
        while let Some(event) = events.next().await {
            let event = event.map_err(|error| Error::Stream(error.to_string()))?;
            if event.data.is_empty() {
                continue;
            }
            match parse(self.kind, &event.event, &event.data, run_id.as_deref())? {
                RunEvent::Started(id) => {
                    run_id.get_or_insert(id);
                }
                RunEvent::ToolStarted { call_id, name } => {
                    if let Some(progress) = progress
                        && started.insert(call_id)
                    {
                        let _ = progress.send(ToolStarted { name });
                    }
                }
                RunEvent::Done(text) => {
                    return Ok(Answer {
                        text,
                        run_id: run_id.clone().unwrap_or_default(),
                    });
                }
                RunEvent::Empty => return Err(Error::EmptyAnswer),
                RunEvent::Failed(reason) => return Err(Error::RunFailed(reason)),
                RunEvent::Cancelled(reason) => return Err(Error::Cancelled(reason)),
                RunEvent::Paused => return Err(Error::Paused),
                RunEvent::Ignored => {}
            }
        }
        Err(Error::StreamEnded)
    }
}

/// A started run whose caller may drop [`Runs::run`] before the run ends. Dropped while it
/// still holds the run's id, it asks Agno to cancel that run.
struct Unfinished {
    client: AgnoClient,
    kind: Kind,
    id: String,
    session: Session,
    run_id: Option<String>,
}

impl Drop for Unfinished {
    fn drop(&mut self) {
        let Some(run_id) = self.run_id.take() else {
            return;
        };
        let Ok(runtime) = tokio::runtime::Handle::try_current() else {
            return;
        };
        let client = self.client.clone();
        let kind = self.kind;
        let id = std::mem::take(&mut self.id);
        let session = self.session.clone();
        runtime.spawn(async move {
            let _ = Runs::new(&client, kind)
                .cancel(&id, &session, &run_id)
                .await;
        });
    }
}
