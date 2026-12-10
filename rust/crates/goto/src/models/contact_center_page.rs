/// One page of a Contact Center Analytics report.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ContactCenterPage<T> {
    pub items: Vec<T>,
    /// The marker of the next page, or `None` on the last. GoTo keeps it for ten minutes.
    pub next_page_marker: Option<String>,
}
