use std::future::Future;

use chrono::{DateTime, Utc};
use goto::models::{AgentStatus, ContactCenterPage, QueueCaller};

use super::{MAX_PAGES, Stats, StatsError};

/// What a person does when GoTo refuses the Contact Center reports to the key.
const NO_SCOPE: &str = "GoTo refused the Contact Center reports to this feature's key. The key needs the scopes queue-caller.v1.read and cc-analytics.v1.agent-status.read, its user must be a Super Admin or Admin, and the account needs the Contact Center Complete licence.";
const BUSY: &str = "GoTo's Contact Center reports allow about ten requests a minute, and other asks used them up. Try again in a minute.";

impl Stats {
    /// Every queue visit that started between `start` and `end`.
    pub(super) async fn read_queue_callers(
        &self,
        start: DateTime<Utc>,
        end: DateTime<Utc>,
    ) -> Result<Vec<QueueCaller>, StatsError> {
        let mut visits = self
            .read_pages(|marker| async move {
                self.goto
                    .contact_center()
                    .queue_callers_page(start, end, marker.as_deref())
                    .await
            })
            .await?;
        visits.retain(|visit| {
            visit
                .start_time
                .is_some_and(|at| (start..end).contains(&at))
        });
        Ok(visits)
    }

    /// Every agent state between `start` and `end`, once per queue the agent is in.
    pub(super) async fn read_agent_statuses(
        &self,
        start: DateTime<Utc>,
        end: DateTime<Utc>,
    ) -> Result<Vec<AgentStatus>, StatsError> {
        self.read_pages(|marker| async move {
            self.goto
                .contact_center()
                .agent_statuses_page(start, end, marker.as_deref())
                .await
        })
        .await
    }

    /// Every page of one report, each request after its turn at the Contact Center limiter.
    async fn read_pages<T, F, Fut>(&self, page: F) -> Result<Vec<T>, StatsError>
    where
        F: Fn(Option<String>) -> Fut,
        Fut: Future<Output = Result<ContactCenterPage<T>, goto::Error>>,
    {
        let mut items = Vec::new();
        let mut marker: Option<String> = None;
        for _ in 0..MAX_PAGES {
            self.contact_center_limiter.until_ready().await;
            let read = page(marker.take()).await.map_err(refused)?;
            items.extend(read.items);
            marker = read.next_page_marker;
            if marker.is_none() {
                return Ok(items);
            }
        }
        Err(StatsError::Ask(
            "GoTo gave more pages than one ask reads. Ask for a shorter range.".into(),
        ))
    }
}

fn refused(error: goto::Error) -> StatsError {
    match error {
        goto::Error::Api { status: 403, .. } => StatsError::Refused(NO_SCOPE.into()),
        goto::Error::Api { status: 429, .. } => StatsError::Refused(BUSY.into()),
        error => error.into(),
    }
}
