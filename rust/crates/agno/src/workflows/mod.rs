use std::time::Duration;

use tokio::sync::mpsc::UnboundedSender;

use crate::models::{Answer, RunOptions, Session, ToolStarted};
use crate::runs::{Kind, Runs};
use crate::{AgnoClient, Error};

/// The workflows of the Hub's AgentOS, each by its entry name.
#[derive(Debug, Clone, Copy)]
pub struct Workflows<'a> {
    runs: Runs<'a>,
}

impl<'a> Workflows<'a> {
    pub(crate) fn new(client: &'a AgnoClient) -> Self {
        Self {
            runs: Runs::new(client, Kind::Workflow),
        }
    }

    /// Runs the workflow `workflow` with `message` in `session` and waits for its answer.
    ///
    /// The run streams its events: `progress` gets a [`ToolStarted`] the first time each tool
    /// call begins. A run that fails, is cancelled or ends with no answer is an error. When
    /// `wait` runs out first, or the run waits for a person's yes, the run is cancelled and this
    /// is [`Error::Timeout`] or [`Error::Paused`]. The note it signs runs this one workflow only.
    pub async fn run(
        &self,
        workflow: &str,
        session: &Session,
        message: &str,
        options: RunOptions<'_>,
        progress: Option<UnboundedSender<ToolStarted>>,
        wait: Duration,
    ) -> Result<Answer, Error> {
        self.runs
            .run(workflow, session, message, options, progress, wait)
            .await
    }

    /// Asks Agno to stop the run `run_id` of the workflow `workflow` in `session`.
    pub async fn cancel(
        &self,
        workflow: &str,
        session: &Session,
        run_id: &str,
    ) -> Result<(), Error> {
        self.runs.cancel(workflow, session, run_id).await
    }
}
