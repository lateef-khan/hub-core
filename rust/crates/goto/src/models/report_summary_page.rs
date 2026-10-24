use serde_json::Value;

use super::ReportSummary;
use crate::utils::json::{items, text};

/// One page of GoTo's call list.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ReportSummaryPage {
    pub calls: Vec<ReportSummary>,
    /// The marker of the next page, or `None` on the last.
    pub next_page_marker: Option<String>,
}

impl ReportSummaryPage {
    pub fn read(page: &Value) -> Self {
        Self {
            calls: items(page, "items")
                .filter_map(ReportSummary::read)
                .collect(),
            next_page_marker: text(page, &["nextPageMarker"])
                .filter(|marker| !marker.is_empty())
                .map(str::to_owned),
        }
    }
}
