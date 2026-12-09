use super::ReportSummaryItem;
use crate::page::Page;

/// One page of GoTo's call list, each call as GoTo sends it.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ReportSummaryItemPage {
    pub items: Vec<ReportSummaryItem>,
    /// The marker of the next page, or `None` on the last.
    pub next_page_marker: Option<String>,
}

impl ReportSummaryItemPage {
    pub(crate) fn from_page(page: Page<ReportSummaryItem>) -> Self {
        Self {
            next_page_marker: page.next_page_marker().map(str::to_owned),
            items: page.items,
        }
    }
}
