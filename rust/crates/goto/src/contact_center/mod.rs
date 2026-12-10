mod report_range;

use chrono::{DateTime, Utc};
use serde::de::DeserializeOwned;

use crate::client::Host;
use crate::models::{AgentStatus, ContactCenterPage, QueueCaller};
use crate::page::Page;
use crate::{Error, GoToClient};
use report_range::ReportRange;

/// The most queue visits one page holds.
const QUEUE_CALLERS_PAGE: u32 = 500;
/// The most hours of agent states one page holds.
const AGENT_STATUS_HOURS: u32 = 24;

/// GoTo's Contact Center Analytics: the history behind the queue caller and agent performance
/// boards. The account needs the Contact Center Complete licence, and the key's user must be an
/// admin. Each report is read with a POST that changes nothing.
/// <https://developer.goto.com/GoToConnect/#tag/Contact-Center-Analytics-Overview>
#[derive(Debug, Clone, Copy)]
pub struct ContactCenter<'a> {
    client: &'a GoToClient,
}

impl<'a> ContactCenter<'a> {
    pub(crate) fn new(client: &'a GoToClient) -> Self {
        Self { client }
    }

    /// One page of the queue visits that started between `from` and `to`, every queue. Needs
    /// `queue-caller.v1.read`. GoTo takes a `from` at most 13 months old.
    pub async fn queue_callers_page(
        &self,
        from: DateTime<Utc>,
        to: DateTime<Utc>,
        page_marker: Option<&str>,
    ) -> Result<ContactCenterPage<QueueCaller>, Error> {
        self.page(
            "queue-caller-details",
            from,
            to,
            QUEUE_CALLERS_PAGE,
            page_marker,
        )
        .await
    }

    /// One page of the agent states between `from` and `to`, a day per page. Needs
    /// `cc-analytics.v1.agent-status.read`.
    pub async fn agent_statuses_page(
        &self,
        from: DateTime<Utc>,
        to: DateTime<Utc>,
        page_marker: Option<&str>,
    ) -> Result<ContactCenterPage<AgentStatus>, Error> {
        self.page("agent-statuses", from, to, AGENT_STATUS_HOURS, page_marker)
            .await
    }

    async fn page<T: DeserializeOwned>(
        &self,
        report: &str,
        from: DateTime<Utc>,
        to: DateTime<Utc>,
        page_size: u32,
        page_marker: Option<&str>,
    ) -> Result<ContactCenterPage<T>, Error> {
        let url = self.client.url(
            Host::Api,
            &[
                "contact-center-analytics",
                "v1",
                "accounts",
                self.client.account_key()?,
                report,
            ],
        );
        let range = ReportRange {
            start_time: from,
            end_time: to,
            page_size,
            page_marker,
        };
        let page: Page<T> = self.client.post_read(url, &range).await?;
        Ok(ContactCenterPage {
            next_page_marker: page.next_page_marker().map(str::to_owned),
            items: page.items,
        })
    }
}
