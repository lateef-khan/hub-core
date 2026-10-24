use chrono::{DateTime, Utc};

use crate::client::{Host, MAX_PAGES};
use crate::models::{CallReport, ReportSummary, ReportSummaryPage};
use crate::{Error, GoToClient};

/// The most calls one page of the call list holds.
const PAGE_SIZE: &str = "1000";

/// The reports GoTo writes after each call. Needs `cr.v1.read`.
#[derive(Debug, Clone, Copy)]
pub struct CallReports<'a> {
    client: &'a GoToClient,
}

impl<'a> CallReports<'a> {
    pub(crate) fn new(client: &'a GoToClient) -> Self {
        Self { client }
    }

    /// One page of the calls that ended between `from` and `to`. GoTo allows at most 31 days.
    /// `page_marker` is the marker the last page gave, or `None` for the first.
    pub async fn summaries_page(
        &self,
        from: DateTime<Utc>,
        to: DateTime<Utc>,
        page_marker: Option<&str>,
    ) -> Result<ReportSummaryPage, Error> {
        let mut url = self
            .client
            .url(Host::Api, &["call-events-report", "v1", "report-summaries"]);
        {
            let mut query = url.query_pairs_mut();
            query
                .append_pair("accountKey", self.client.account_key()?)
                .append_pair("startTime", &wire_time(from))
                .append_pair("endTime", &wire_time(to))
                .append_pair("pageSize", PAGE_SIZE);
            if let Some(marker) = page_marker {
                query.append_pair("pageMarker", marker);
            }
        }
        Ok(ReportSummaryPage::read(&self.client.get(url).await?))
    }

    /// Every call that ended between `from` and `to`, all pages.
    pub async fn list_summaries(
        &self,
        from: DateTime<Utc>,
        to: DateTime<Utc>,
    ) -> Result<Vec<ReportSummary>, Error> {
        let mut calls = Vec::new();
        let mut marker: Option<String> = None;
        for _ in 0..MAX_PAGES {
            let page = self.summaries_page(from, to, marker.as_deref()).await?;
            calls.extend(page.calls);
            marker = page.next_page_marker;
            if marker.is_none() {
                return Ok(calls);
            }
        }
        Err(Error::TooManyPages(MAX_PAGES))
    }

    /// The full report of every call between `from` and `to` that can be worth a note, in the
    /// order GoTo lists them. A call whose report GoTo does not have yet is left out.
    pub async fn list(
        &self,
        from: DateTime<Utc>,
        to: DateTime<Utc>,
    ) -> Result<Vec<CallReport>, Error> {
        let mut reports = Vec::new();
        for call in self.list_summaries(from, to).await? {
            if call.may_be_logged
                && let Some(report) = self.get(&call.id).await?
            {
                reports.push(report);
            }
        }
        Ok(reports)
    }

    /// The full report of one call, by its `conversationSpaceId`. `None` while GoTo does not
    /// have it: a call that has not ended.
    pub async fn get(&self, call_id: &str) -> Result<Option<CallReport>, Error> {
        let url = self
            .client
            .url(Host::Api, &["call-events-report", "v1", "reports", call_id]);
        match self.client.get(url).await {
            Ok(report) => CallReport::read(&report).map(Some),
            Err(Error::Api { status: 404, .. }) => Ok(None),
            Err(error) => Err(error),
        }
    }
}

fn wire_time(at: DateTime<Utc>) -> String {
    at.format("%Y-%m-%dT%H:%M:%S%.3fZ").to_string()
}
