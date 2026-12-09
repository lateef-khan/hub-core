use super::{ReportSummary, ReportSummaryItemPage};

/// One page of GoTo's call list.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ReportSummaryPage {
    pub calls: Vec<ReportSummary>,
    /// The marker of the next page, or `None` on the last.
    pub next_page_marker: Option<String>,
}

impl ReportSummaryPage {
    pub(crate) fn from_items(page: ReportSummaryItemPage) -> Self {
        Self {
            calls: page
                .items
                .into_iter()
                .filter_map(ReportSummary::from_item)
                .collect(),
            next_page_marker: page.next_page_marker,
        }
    }
}
